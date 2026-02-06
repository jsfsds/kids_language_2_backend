"""
MQTT 消息处理器 (v2)
处理来自硬件设备的 MQTT 消息
- agent_type: chapter_type 更新接口
- object_detected_v2: 物体识别触发对话接口
"""
import json
import logging
import threading
from django.db import transaction
from user_system.models import User, UserStudyPlan, UserOngoingPlan
from .mqtt_client import mqtt_client_v2

logger = logging.getLogger(__name__)

# ============== 防重复请求锁机制 ==============
_processing_locks = {}
_locks_mutex = threading.Lock()


def _get_processing_lock(device_id: str, topic_type: str) -> threading.Lock:
    """获取或创建指定设备和主题类型的处理锁"""
    key = (device_id, topic_type)
    with _locks_mutex:
        if key not in _processing_locks:
            _processing_locks[key] = threading.Lock()
        return _processing_locks[key]


def _try_acquire_lock(device_id: str, topic_type: str) -> bool:
    """尝试获取处理锁（非阻塞）"""
    lock = _get_processing_lock(device_id, topic_type)
    return lock.acquire(blocking=False)


def _release_lock(device_id: str, topic_type: str):
    """释放处理锁"""
    lock = _get_processing_lock(device_id, topic_type)
    try:
        lock.release()
    except RuntimeError:
        pass
# ============== 防重复请求锁机制结束 ==============


def _send_agent_type_response(device_id, status, message, chapter_type=None, device_battery=None):
    """
    发送 agent_type MQTT 响应消息

    Args:
        device_id: 设备ID
        status: 状态码 ('success' / 'error' / 'busy')
        message: 响应消息
        chapter_type: 更新后的 chapter_type（可选）
        device_battery: 设备电量（可选，字符串格式）
    """
    response_topic = f"server/device/{device_id}/agent_type/response"
    response_data = {
        "status": status,
        "message": message,
        "device_id": device_id,
    }

    if chapter_type:
        response_data["chapter_type"] = chapter_type

    if device_battery is not None:
        response_data["device_battery"] = device_battery

    try:
        mqtt_client_v2.publish(response_topic, response_data, qos=1)
        logger.info(f"已发送 agent_type 响应消息到 {response_topic}: {status}")
    except Exception as e:
        logger.error(f"发送 agent_type 响应消息失败: {e}")


def handle_device_agent_type(topic, payload):
    """
    处理设备 agent_type 消息（v2 - 使用 chapter_type）

    主题: device/agent_type
    消息格式: {
        "device_id": "string",
        "chapter_type": "string",
        "device_battery": number | null  (可选)
    }

    响应主题: server/device/{device_id}/agent_type/response
    响应格式: {
        "status": "success" | "error" | "busy",
        "message": "string",
        "device_id": "string",
        "chapter_type": "string"  (仅在成功时包含),
        "device_battery": "string" | null  (仅在成功时包含)
    }
    """
    device_id = None
    chapter_type = None
    device_battery = None
    lock_acquired = False

    try:
        data = json.loads(payload)
        device_id = data.get("device_id")
        chapter_type = data.get("chapter_type")
        device_battery = data.get("device_battery")

        if not device_id:
            logger.error("收到 device/agent_type 消息，但缺少 device_id")
            _send_agent_type_response("unknown", "error", "缺少 device_id 字段")
            return

        # 防重复请求
        if not _try_acquire_lock(device_id, "agent_type"):
            logger.warning(f"设备 {device_id} 的 agent_type 请求正在处理中，拒绝重复请求")
            _send_agent_type_response(device_id, "busy", "请求正在处理中，请稍后重试")
            return
        lock_acquired = True

        if not chapter_type:
            logger.error(f"收到 device/agent_type 消息，但缺少 chapter_type (device_id: {device_id})")
            _send_agent_type_response(device_id, "error", "缺少 chapter_type 字段")
            return

        # 查找绑定该 device_id 的用户并更新
        try:
            with transaction.atomic():
                user = User.objects.get(device_id=device_id)
                user.chapter_type = chapter_type

                # 更新设备电量（如果提供）
                if device_battery is not None:
                    from decimal import Decimal, InvalidOperation
                    try:
                        user.device_battery = Decimal(str(device_battery))
                        logger.info(f"已更新用户 {user.username} 的 device_battery 为 {device_battery}")
                    except (InvalidOperation, ValueError) as e:
                        logger.warning(f"device_battery 值无效: {device_battery}, 错误: {e}")

                user.save()
                logger.info(
                    f"已更新用户 {user.username} (device_id: {device_id}) "
                    f"的 chapter_type 为 {chapter_type}"
                )

                _send_agent_type_response(
                    device_id,
                    "success",
                    f"chapter_type 已更新为 {chapter_type}",
                    chapter_type,
                    str(user.device_battery) if user.device_battery is not None else None,
                )
        except User.DoesNotExist:
            logger.warning(
                f"收到 device/agent_type 消息，"
                f"但未找到绑定 device_id={device_id} 的用户"
            )
            _send_agent_type_response(
                device_id, "error", f"未找到绑定 device_id={device_id} 的用户"
            )
        except Exception as e:
            logger.error(f"更新用户 chapter_type 时出错: {e}")
            _send_agent_type_response(device_id, "error", f"更新失败: {str(e)}")

    except json.JSONDecodeError as e:
        logger.error(f"解析 device/agent_type 消息 JSON 失败: {e}, 原始消息: {payload}")
        if device_id:
            _send_agent_type_response(device_id, "error", f"JSON 解析失败: {str(e)}")
        else:
            _send_agent_type_response("unknown", "error", f"JSON 解析失败: {str(e)}")
    except Exception as e:
        logger.error(f"处理 device/agent_type 消息时出错: {e}")
        if device_id:
            _send_agent_type_response(device_id, "error", f"处理消息时出错: {str(e)}")
        else:
            _send_agent_type_response("unknown", "error", f"处理消息时出错: {str(e)}")
    finally:
        if lock_acquired and device_id:
            _release_lock(device_id, "agent_type")


# ============== object_detected_v2 处理 ==============


def _send_object_detected_response(device_id, status, message, **extra_fields):
    """
    发送 object_detected 非流式成功/错误响应

    主题: server/device/{device_id}/object_detected/response_v2
    """
    response_topic = f"server/device/{device_id}/object_detected/response_v2"
    response_data = {
        "status": status,
        "message": message,
        "device_id": device_id,
    }
    response_data.update(extra_fields)

    try:
        mqtt_client_v2.publish(response_topic, response_data, qos=1)
        logger.info(f"已发送 object_detected 响应到 {response_topic}: {status}")
    except Exception as e:
        logger.error(f"发送 object_detected 响应失败: {e}")


def _send_agent_stream_token(device_id, content):
    """发送流式 token 消息"""
    topic = f"server/device/{device_id}/object_detected/agent_response_v2"
    mqtt_client_v2.publish(topic, {
        "type": "stream",
        "content": content,
    }, qos=0)


def _send_agent_complete_response(device_id, response_data):
    """发送完整的 agent 响应消息"""
    topic = f"server/device/{device_id}/object_detected/agent_response_v2"
    response_data["type"] = "complete"
    response_data["status"] = "success"
    mqtt_client_v2.publish(topic, response_data, qos=1)
    logger.info(f"已发送 agent 完整响应到 {topic}")


def _send_agent_error_response(device_id, error_message):
    """发送 agent 错误消息"""
    topic = f"server/device/{device_id}/object_detected/agent_response_v2"
    mqtt_client_v2.publish(topic, {
        "type": "error",
        "status": "error",
        "message": error_message,
        "device_id": device_id,
    }, qos=1)
    logger.error(f"已发送 agent 错误响应: {error_message}")


def handle_object_detected_v2(topic, payload):
    """
    处理物体识别触发对话消息（v2）

    主题: device/object_detected_v2
    消息格式: {
        "device_id": "string",
        "object_name": "string"
    }

    响应流程：
    1. 数据处理（查询/创建 conversation 等）
    2. 发送非流式成功响应 response_v2
    3. 调用 Agent 流式输出
    4. 发送流式 token → agent_response_v2 {type: "stream"}
    5. Agent 完成后发送完整响应 → agent_response_v2 {type: "complete"}
    """
    device_id = None
    lock_acquired = False

    try:
        data = json.loads(payload)
        device_id = data.get("device_id")
        object_name = data.get("object_name")

        # ---- 参数校验 ----
        if not device_id:
            logger.error("收到 object_detected_v2 消息，但缺少 device_id")
            _send_object_detected_response("unknown", "error", "缺少 device_id 字段")
            return

        if not object_name:
            logger.error(f"收到 object_detected_v2 消息，但缺少 object_name (device: {device_id})")
            _send_object_detected_response(device_id, "error", "缺少 object_name 字段")
            return

        # ---- 防重复请求 ----
        if not _try_acquire_lock(device_id, "object_detected"):
            logger.warning(f"设备 {device_id} 的 object_detected 请求正在处理中")
            _send_object_detected_response(device_id, "busy", "请求正在处理中，请稍后重试")
            return
        lock_acquired = True

        # ---- 数据处理：查询用户、conversation、学习计划 ----
        try:
            user = User.objects.get(device_id=device_id)
        except User.DoesNotExist:
            _send_object_detected_response(device_id, "error", f"未找到绑定设备 {device_id} 的用户")
            return

        user_id = str(user.id)
        chapter_type = user.chapter_type or "fruit"

        # 查询或创建 conversation
        from .models import Conversation, PresetObjectIdentification

        conversation = Conversation.objects.filter(
            device_id=device_id,
            object_name=object_name,
            chapter_type=chapter_type,
        ).first()

        if conversation:
            # 已有对话记录，meet_count +1
            conversation.meet_count += 1
            conversation.save(update_fields=["meet_count", "updated_at"])
            logger.info(
                f"找到已有 conversation {conversation.id}，"
                f"meet_count 更新为 {conversation.meet_count}"
            )
        else:
            # 新建 conversation
            # 尝试从预设表查询 object_identification
            preset = PresetObjectIdentification.objects.filter(
                chapter_type=chapter_type,
                object_name=object_name,
            ).first()

            conversation = Conversation.objects.create(
                user=user,
                device_id=device_id,
                object_name=object_name,
                object_identification=preset.object_identification if preset else None,
                object_identification_english=preset.object_identification_english if preset else None,
                object_description=preset.description if preset else None,
                description_english=preset.description_english if preset else None,
                chapter_type=chapter_type,
                meet_count=1,
                is_active=True,
            )
            logger.info(f"创建新 conversation {conversation.id}")

        # 查询激活的学习计划
        active_plans = UserStudyPlan.objects.filter(
            user=user,
            is_activated=True,
            is_locked=False,
        ).values_list("id", flat=True)
        plan_ids = list(active_plans)

        # ---- 发送非流式成功响应 ----
        _send_object_detected_response(
            device_id=device_id,
            status="success",
            message="物体识别处理成功，Agent正在生成回复",
            conversation_id=conversation.id,
            object_name=object_name,
            object_identification=conversation.object_identification,
            object_identification_english=conversation.object_identification_english,
            meet_count=conversation.meet_count,
            chapter_type=chapter_type,
        )

        # ---- 构建 Agent Context ----
        agent_context = {
            "object_name": object_name,
            "object_identification": conversation.object_identification or "",
            "object_identification_english": conversation.object_identification_english or "",
            "description_english": conversation.description_english or "",
            "object_persona": conversation.object_persona,
            "chapter_type": chapter_type,
            "conversation_id": conversation.id,
            "user_id": user_id,
            "plan_ids": plan_ids,
            "meet_count": conversation.meet_count,
            "device_id": device_id,
        }

        # ---- 流式 Token 缓冲区 ----
        token_buffer = []

        def on_stream_token(text: str):
            """流式 token 回调：累积后发送"""
            token_buffer.append(text)
            # 每累积一定长度或遇到空格/标点时发送
            buffer_text = "".join(token_buffer)
            if len(buffer_text) >= 3 or text in " .,!?;:":
                _send_agent_stream_token(device_id, buffer_text)
                token_buffer.clear()

        # ---- 调用 Agent ----
        try:
            from .agents.main_agent import invoke_agent_with_stream

            # 首次触发使用默认消息 "Hello!"
            result = invoke_agent_with_stream(
                user_message="Hello!",
                context=agent_context,
                on_token=on_stream_token,
            )

            # 发送缓冲区残余
            if token_buffer:
                _send_agent_stream_token(device_id, "".join(token_buffer))
                token_buffer.clear()

            ai_message = result.get("ai_message", "")
            words_used_id_raw = result.get("words_used_id", [])
            ai_mood = result.get("ai_mood", "happy")
            is_blocked = result.get("is_guardrail_blocked", False)

            # ---- 后处理：组装 words_used_id 详情 ----
            words_used_detail = []
            if words_used_id_raw and not is_blocked:
                try:
                    ongoing_words = UserOngoingPlan.objects.filter(
                        id__in=words_used_id_raw
                    ).values("id", "words", "part_of_speech", "chinese_translation")

                    for w in ongoing_words:
                        words_used_detail.append({
                            "id": w["id"],
                            "words": w["words"],
                            "part_of_speech": w["part_of_speech"],
                            "chinese_translation": w["chinese_translation"],
                        })
                except Exception as e:
                    logger.error(f"查询 words_used_id 详情失败: {e}")

            # ---- 存储 AI 消息到 messages 表 ----
            if not is_blocked:
                try:
                    from .models import Message, AiMood

                    # 查询 mood_id
                    mood_obj = AiMood.objects.filter(mood=ai_mood).first()

                    Message.objects.create(
                        user=user,
                        device_id=device_id,
                        conversation=conversation,
                        sender="ai",
                        message=ai_message,
                        words_used_id=words_used_detail if words_used_detail else None,
                        mood_id=mood_obj,
                        meet_count=conversation.meet_count,
                    )
                    logger.info(f"AI 消息已存入 messages 表 (conversation: {conversation.id})")
                except Exception as e:
                    logger.error(f"存储 AI 消息失败: {e}", exc_info=True)

            # ---- 更新 conversation 中的身份信息（如果是命名 agent 新生成的）----
            conversation.refresh_from_db()

            # ---- 发送完整响应 ----
            _send_agent_complete_response(device_id, {
                "device_id": device_id,
                "conversation_id": conversation.id,
                "message": ai_message,
                "meet_count": conversation.meet_count,
                "object_identification": conversation.object_identification or "",
                "object_identification_english": conversation.object_identification_english or "",
                "words_used_id": words_used_detail,
                "ai_mood": ai_mood,
            })

        except Exception as e:
            logger.error(f"Agent 调用失败: {e}", exc_info=True)
            _send_agent_error_response(device_id, f"Agent 生成失败: {str(e)}")

    except json.JSONDecodeError as e:
        logger.error(f"解析 object_detected_v2 消息 JSON 失败: {e}")
        if device_id:
            _send_object_detected_response(device_id, "error", f"JSON 解析失败: {str(e)}")
    except Exception as e:
        logger.error(f"处理 object_detected_v2 消息时出错: {e}", exc_info=True)
        if device_id:
            _send_object_detected_response(device_id, "error", f"处理失败: {str(e)}")
    finally:
        if lock_acquired and device_id:
            _release_lock(device_id, "object_detected")
