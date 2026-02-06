"""
MQTT 消息处理器 (v2)
处理来自硬件设备的 MQTT 消息
- agent_type: chapter_type 更新接口
- object_detected_v2: 物体识别触发对话接口
- user_response_v2: 儿童回复处理 + Word Mastery Agent
- user_stop_v2: 对话结束 + Summary Agent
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


def _fallback_fill_words_used_id(ai_message: str, plan_ids: list[int]) -> list[int]:
    """
    后端兜底逻辑：如果 Agent 返回空 words_used_id，
    但 ai_message 文本中实际包含候选词，则自动补充。

    对 ai_message 做 case-insensitive 单词匹配。
    Returns:
        匹配到的 user_ongoing_plan id 列表
    """
    if not ai_message or not plan_ids:
        return []
    try:
        candidates = list(UserOngoingPlan.objects.filter(
            plan_id__in=plan_ids,
            is_frozen=False,
        ).exclude(
            learned_type="mastered"
        ).values("id", "words"))

        if not candidates:
            return []

        import re
        ai_lower = ai_message.lower()
        matched_ids = []
        for c in candidates:
            word = c["words"].lower().strip()
            if not word:
                continue
            # 用正则做全词匹配，避免 "app" 误匹配 "apple"
            pattern = r'\b' + re.escape(word) + r'\b'
            if re.search(pattern, ai_lower):
                matched_ids.append(c["id"])

        if matched_ids:
            logger.info(
                f"words_used_id 后端兜底: 在 ai_message 中匹配到 {matched_ids}"
            )
        return matched_ids
    except Exception as e:
        logger.error(f"words_used_id 后端兜底失败: {e}")
        return []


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
            # 已有对话记录
            # 仅当 is_active=False 时才 meet_count +1 并设为 active
            if not conversation.is_active:
                conversation.meet_count += 1
                conversation.is_active = True
                conversation.save(update_fields=["meet_count", "is_active", "updated_at"])
                logger.info(
                    f"找到已有 conversation {conversation.id}（was inactive），"
                    f"meet_count 更新为 {conversation.meet_count}, is_active=True"
                )
            else:
                logger.info(
                    f"找到已有 conversation {conversation.id}（already active），"
                    f"meet_count 保持 {conversation.meet_count}"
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

            # ---- 后端兜底：如果 words_used_id 为空但 ai_message 中包含候选词 ----
            if not words_used_id_raw and ai_message and not is_blocked:
                words_used_id_raw = _fallback_fill_words_used_id(ai_message, plan_ids)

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


# ============== user_response_v2 处理 ==============


def _send_user_response_response(device_id, status, message, **extra_fields):
    """
    发送 user_response 非流式响应

    主题: server/device/{device_id}/user_response/response_v2
    """
    response_topic = f"server/device/{device_id}/user_response/response_v2"
    response_data = {
        "status": status,
        "message": message,
        "device_id": device_id,
    }
    response_data.update(extra_fields)

    try:
        mqtt_client_v2.publish(response_topic, response_data, qos=1)
        logger.info(f"已发送 user_response 响应到 {response_topic}: {status}")
    except Exception as e:
        logger.error(f"发送 user_response 响应失败: {e}")


def _send_user_response_stream_token(device_id, content):
    """发送 user_response 流式 token 消息"""
    topic = f"server/device/{device_id}/user_response/agent_response_v2"
    mqtt_client_v2.publish(topic, {
        "type": "stream",
        "content": content,
    }, qos=0)


def _send_user_response_complete(device_id, response_data):
    """发送 user_response 完整 agent 响应"""
    topic = f"server/device/{device_id}/user_response/agent_response_v2"
    response_data["type"] = "complete"
    response_data["status"] = "success"
    mqtt_client_v2.publish(topic, response_data, qos=1)
    logger.info(f"已发送 user_response agent 完整响应到 {topic}")


def _send_user_response_agent_error(device_id, error_message):
    """发送 user_response agent 错误消息"""
    topic = f"server/device/{device_id}/user_response/agent_response_v2"
    mqtt_client_v2.publish(topic, {
        "type": "error",
        "status": "error",
        "message": error_message,
        "device_id": device_id,
    }, qos=1)
    logger.error(f"已发送 user_response agent 错误响应: {error_message}")


def _process_word_mastery(conversation, words_id, ai_message_text, human_message_text, user):
    """
    处理 Word Mastery Agent 评估逻辑

    Args:
        conversation: Conversation 实例
        words_id: 待评估的 word IDs (user_ongoing_plan IDs)
        ai_message_text: AI 上一轮回复
        human_message_text: 儿童回复
        user: User 实例

    Returns:
        tuple: (mastery_results: list[dict], failed_word_ids: list[int])
            mastery_results: 每个单词的评估摘要
            failed_word_ids: 未通过评估的单词 IDs
    """
    from .agents.word_mastery_agent import invoke_word_mastery_agent

    mastery_results = []
    failed_word_ids = []

    # 查询单词详情
    words_detail = list(UserOngoingPlan.objects.filter(
        id__in=words_id
    ).values("id", "words", "part_of_speech", "chinese_translation", "learned_type"))

    if not words_detail:
        logger.warning(f"words_id {words_id} 在 user_ongoing_plan 中未找到记录")
        return mastery_results, failed_word_ids

    # 调用 Word Mastery Agent
    words_for_agent = [
        {
            "id": w["id"],
            "words": w["words"],
            "part_of_speech": w["part_of_speech"],
            "chinese_translation": w["chinese_translation"],
        }
        for w in words_detail
    ]

    try:
        agent_response = invoke_word_mastery_agent(
            ai_message=ai_message_text,
            human_message=human_message_text,
            words=words_for_agent,
        )
    except Exception as e:
        logger.error(f"Word Mastery Agent 调用失败: {e}", exc_info=True)
        return mastery_results, failed_word_ids

    # 构建 word_id → learned_type 映射
    word_detail_map = {w["id"]: w for w in words_detail}

    # 处理每个单词的评估
    from .models import WordsMastery

    for evaluation in agent_response.evaluations:
        word_id = evaluation.word_id

        if word_id not in word_detail_map:
            logger.warning(f"Word Mastery Agent 返回了未知 word_id: {word_id}")
            continue

        # 计算 mastery 分数
        mastery_score = (
            0.40 * evaluation.recognition
            + 0.40 * evaluation.usage
            + 0.20 * evaluation.fluency
        )

        # 判断是否通过
        is_passed = False
        if evaluation.confidence >= 0.55 and mastery_score >= 0.65:
            is_passed = True

        insufficient_evidence = evaluation.confidence < 0.55

        # 写入 words_mastery 表
        try:
            WordsMastery.objects.create(
                conversation=conversation,
                cognition=evaluation.recognition,
                usage=evaluation.usage,
                fluency=evaluation.fluency,
                mastery=mastery_score,
                confidence=evaluation.confidence,
                is_passed=is_passed,
                meet_count=conversation.meet_count,
            )
        except Exception as e:
            logger.error(f"写入 words_mastery 记录失败 (word_id={word_id}): {e}")

        # 如果通过，更新 user_ongoing_plan 状态
        if is_passed:
            _advance_learned_type(word_id)
        elif not insufficient_evidence:
            # 有足够证据但未通过 → 标记为失败
            failed_word_ids.append(word_id)

        # 组装结果摘要
        result_entry = {
            "word_id": word_id,
            "words": word_detail_map[word_id]["words"],
            "recognition": round(evaluation.recognition, 2),
            "usage": round(evaluation.usage, 2),
            "fluency": round(evaluation.fluency, 2),
            "confidence": round(evaluation.confidence, 2),
            "mastery": round(mastery_score, 2),
            "is_passed": is_passed,
            "insufficient_evidence": insufficient_evidence,
        }
        mastery_results.append(result_entry)

    # 更新 learned_percentage
    if any(r["is_passed"] for r in mastery_results):
        try:
            from user_system.utils import update_learned_percentage
            update_learned_percentage(user_id=str(user.id))
        except Exception as e:
            logger.error(f"更新 learned_percentage 失败: {e}")

    return mastery_results, failed_word_ids


def _advance_learned_type(word_id: int):
    """
    推进单词的 learned_type 并冻结

    not_started → learning (frozen, 24h thaw)
    learning → review_due (frozen, 3 days thaw)
    review_due → mastered (frozen forever)
    """
    PROGRESSION = {
        "not_started": "learning",
        "learning": "review_due",
        "review_due": "mastered",
    }

    try:
        word_record = UserOngoingPlan.objects.get(id=word_id)
        current_type = word_record.learned_type
        next_type = PROGRESSION.get(current_type)

        if next_type:
            word_record.learned_type = next_type
            word_record.is_frozen = True
            word_record.save(update_fields=["learned_type", "is_frozen", "updated_at"])
            logger.info(
                f"单词 {word_record.words} (id={word_id}) 状态推进: "
                f"{current_type} → {next_type}, is_frozen=True"
            )
        else:
            logger.debug(f"单词 {word_record.words} (id={word_id}) 已达最终状态: {current_type}")

    except UserOngoingPlan.DoesNotExist:
        logger.error(f"更新 learned_type 失败: word_id={word_id} 不存在")
    except Exception as e:
        logger.error(f"更新 learned_type 失败 (word_id={word_id}): {e}")


def handle_user_response_v2(topic, payload):
    """
    处理儿童回复消息（v2）

    主题: device/user_response_v2
    消息格式: {
        "human_audio_message": "text",
        "device_id": "string",
        "conversation_id": int,
        "words_id": []
    }

    响应流程：
    1. 存储儿童消息到 messages 表
    2. 如果 words_id 不为空 → 调用 Word Mastery Agent
    3. 发送非流式 response_v2（含 mastery 结果）
    4. 调用 Main Agent（流式输出）
    5. 发送 agent_response_v2（流式 + 完整）
    """
    device_id = None
    lock_acquired = False

    try:
        data = json.loads(payload)
        device_id = data.get("device_id")
        conversation_id = data.get("conversation_id")
        human_audio_message = data.get("human_audio_message", "")
        words_id = data.get("words_id", [])

        # ---- 参数校验 ----
        if not device_id:
            logger.error("收到 user_response_v2 消息，但缺少 device_id")
            _send_user_response_response("unknown", "error", "缺少 device_id 字段")
            return

        if not conversation_id:
            logger.error(f"收到 user_response_v2 消息，但缺少 conversation_id (device: {device_id})")
            _send_user_response_response(device_id, "error", "缺少 conversation_id 字段")
            return

        if not human_audio_message:
            logger.error(f"收到 user_response_v2 消息，但缺少 human_audio_message (device: {device_id})")
            _send_user_response_response(device_id, "error", "缺少 human_audio_message 字段")
            return

        # ---- 防重复请求 ----
        if not _try_acquire_lock(device_id, "user_response"):
            logger.warning(f"设备 {device_id} 的 user_response 请求正在处理中")
            _send_user_response_response(device_id, "busy", "请求正在处理中，请稍后重试")
            return
        lock_acquired = True

        # ---- 查询 conversation 和 user ----
        from .models import Conversation, Message

        try:
            conversation = Conversation.objects.get(id=conversation_id)
        except Conversation.DoesNotExist:
            _send_user_response_response(device_id, "error", f"未找到 conversation_id={conversation_id}")
            return

        try:
            user = User.objects.get(device_id=device_id)
        except User.DoesNotExist:
            _send_user_response_response(device_id, "error", f"未找到绑定设备 {device_id} 的用户")
            return

        user_id = str(user.id)
        chapter_type = user.chapter_type or "fruit"

        # ---- Step 1: 存储儿童消息到 messages 表 ----
        try:
            Message.objects.create(
                user=user,
                device_id=device_id,
                conversation=conversation,
                sender="human",
                message=human_audio_message,
                words_used_id=None,
                mood_id=None,
                meet_count=conversation.meet_count,
            )
            logger.info(f"儿童消息已存入 messages 表 (conversation: {conversation_id})")
        except Exception as e:
            logger.error(f"存储儿童消息失败: {e}", exc_info=True)

        # ---- Step 2: Word Mastery Agent（如果有 words_id）----
        mastery_results = []
        failed_word_ids = []

        if words_id:
            # 查询最近一条 AI 消息
            latest_ai_msg = Message.objects.filter(
                conversation_id=conversation_id,
                sender="ai",
            ).order_by("-created_at").first()

            ai_message_text = latest_ai_msg.message if latest_ai_msg else ""

            mastery_results, failed_word_ids = _process_word_mastery(
                conversation=conversation,
                words_id=words_id,
                ai_message_text=ai_message_text,
                human_message_text=human_audio_message,
                user=user,
            )

        # ---- Step 3: 发送非流式 response_v2 ----
        _send_user_response_response(
            device_id=device_id,
            status="success",
            message="用户回复处理成功，Agent正在生成回复",
            conversation_id=conversation_id,
            mastery_results=mastery_results,
        )

        # ---- Step 4 & 5: 调用 Main Agent 并流式输出 ----
        # 查询激活的学习计划
        active_plans = UserStudyPlan.objects.filter(
            user=user,
            is_activated=True,
            is_locked=False,
        ).values_list("id", flat=True)
        plan_ids = list(active_plans)

        # 构建 Agent Context
        agent_context = {
            "object_name": conversation.object_name,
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
            "recently_failed_word_ids": failed_word_ids,
        }

        # 流式 Token 缓冲区
        token_buffer = []

        def on_stream_token(text: str):
            """流式 token 回调"""
            token_buffer.append(text)
            buffer_text = "".join(token_buffer)
            if len(buffer_text) >= 3 or text in " .,!?;:":
                _send_user_response_stream_token(device_id, buffer_text)
                token_buffer.clear()

        try:
            from .agents.main_agent import invoke_agent_with_stream

            # 使用儿童的实际消息（非 Hello!）
            result = invoke_agent_with_stream(
                user_message=human_audio_message,
                context=agent_context,
                on_token=on_stream_token,
            )

            # 发送缓冲区残余
            if token_buffer:
                _send_user_response_stream_token(device_id, "".join(token_buffer))
                token_buffer.clear()

            ai_message = result.get("ai_message", "")
            words_used_id_raw = result.get("words_used_id", [])
            ai_mood = result.get("ai_mood", "happy")
            is_blocked = result.get("is_guardrail_blocked", False)

            # ---- 后端兜底：如果 words_used_id 为空但 ai_message 中包含候选词 ----
            if not words_used_id_raw and ai_message and not is_blocked:
                words_used_id_raw = _fallback_fill_words_used_id(ai_message, plan_ids)

            # 组装 words_used_id 详情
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

            # 存储 AI 消息到 messages 表
            if not is_blocked:
                try:
                    from .models import AiMood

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
                    logger.info(f"AI 消息已存入 messages 表 (conversation: {conversation_id})")
                except Exception as e:
                    logger.error(f"存储 AI 消息失败: {e}", exc_info=True)

            # 发送完整响应
            _send_user_response_complete(device_id, {
                "device_id": device_id,
                "conversation_id": conversation_id,
                "message": ai_message,
                "meet_count": conversation.meet_count,
                "object_identification": conversation.object_identification or "",
                "object_identification_english": conversation.object_identification_english or "",
                "words_used_id": words_used_detail,
                "ai_mood": ai_mood,
            })

        except Exception as e:
            logger.error(f"Agent 调用失败 (user_response): {e}", exc_info=True)
            _send_user_response_agent_error(device_id, f"Agent 生成失败: {str(e)}")

    except json.JSONDecodeError as e:
        logger.error(f"解析 user_response_v2 消息 JSON 失败: {e}")
        if device_id:
            _send_user_response_response(device_id, "error", f"JSON 解析失败: {str(e)}")
    except Exception as e:
        logger.error(f"处理 user_response_v2 消息时出错: {e}", exc_info=True)
        if device_id:
            _send_user_response_response(device_id, "error", f"处理失败: {str(e)}")
    finally:
        if lock_acquired and device_id:
            _release_lock(device_id, "user_response")


# ============== user_stop_v2 处理 ==============


def _send_user_stop_response(device_id, status, message, **extra_fields):
    """
    发送 user_stop 响应

    主题: server/device/{device_id}/user_stop/response_v2
    """
    response_topic = f"server/device/{device_id}/user_stop/response_v2"
    response_data = {
        "status": status,
        "message": message,
        "device_id": device_id,
    }
    response_data.update(extra_fields)

    try:
        mqtt_client_v2.publish(response_topic, response_data, qos=1)
        logger.info(f"已发送 user_stop 响应到 {response_topic}: {status}")
    except Exception as e:
        logger.error(f"发送 user_stop 响应失败: {e}")


def handle_user_stop_v2(topic, payload):
    """
    处理对话结束消息（v2）

    主题: device/user_stop_v2
    消息格式: {
        "device_id": "string",
        "conversation_id": int
    }

    响应流程：
    1. 设置 conversation.is_active = False
    2. 收集上下文数据（longterm_memory, messages, words_mastery）
    3. 调用 Summary Agent
    4. 更新 longterm_memories 表
    5. 发送响应
    """
    device_id = None
    lock_acquired = False

    try:
        data = json.loads(payload)
        device_id = data.get("device_id")
        conversation_id = data.get("conversation_id")

        # ---- 参数校验 ----
        if not device_id:
            logger.error("收到 user_stop_v2 消息，但缺少 device_id")
            _send_user_stop_response("unknown", "error", "缺少 device_id 字段")
            return

        if not conversation_id:
            logger.error(f"收到 user_stop_v2 消息，但缺少 conversation_id (device: {device_id})")
            _send_user_stop_response(device_id, "error", "缺少 conversation_id 字段")
            return

        # ---- 防重复请求 ----
        if not _try_acquire_lock(device_id, "user_stop"):
            logger.warning(f"设备 {device_id} 的 user_stop 请求正在处理中")
            _send_user_stop_response(device_id, "busy", "请求正在处理中，请稍后重试")
            return
        lock_acquired = True

        from .models import Conversation, Message, LongtermMemory, WordsMastery

        # ---- Step 1: 设置 conversation.is_active = False ----
        try:
            conversation = Conversation.objects.get(id=conversation_id)
        except Conversation.DoesNotExist:
            _send_user_stop_response(device_id, "error", f"未找到 conversation_id={conversation_id}")
            return

        conversation.is_active = False
        conversation.save(update_fields=["is_active", "updated_at"])
        logger.info(f"Conversation {conversation_id} is_active 已设为 False")

        # ---- Step 2: 收集 Summary Agent 上下文 ----
        # 2a: 查询 longterm_memory
        longterm_mem = LongtermMemory.objects.filter(
            conversation_id=conversation_id
        ).first()

        existing_memory = {
            "personality_traits": longterm_mem.personality_traits if longterm_mem else None,
            "interest_topics": longterm_mem.interest_topics if longterm_mem else None,
            "motivation_triggers": longterm_mem.motivation_triggers if longterm_mem else None,
            "english_level": longterm_mem.english_level if longterm_mem else None,
        }

        # 2b: 查询本次 meet 的消息
        meet_messages = list(
            Message.objects.filter(
                conversation_id=conversation_id,
                meet_count=conversation.meet_count,
            ).order_by("created_at").values("sender", "message")
        )

        # 2c: 查询本次 meet 的 words_mastery
        meet_mastery = list(
            WordsMastery.objects.filter(
                conversation_id=conversation_id,
                meet_count=conversation.meet_count,
            ).values("cognition", "usage", "fluency", "mastery", "confidence", "is_passed")
        )

        # ---- Step 3: 调用 Summary Agent ----
        summary_result = None
        try:
            from .agents.summary_agent import invoke_summary_agent

            summary_result = invoke_summary_agent(
                existing_memory=existing_memory,
                meet_messages=meet_messages,
                meet_mastery=meet_mastery,
            )
            logger.info(f"Summary Agent 输出: update_reason={summary_result.update_reason}")
        except Exception as e:
            logger.error(f"Summary Agent 调用失败: {e}", exc_info=True)

        # ---- Step 4: 更新 longterm_memories 表 ----
        memory_updated = False
        if summary_result:
            update_fields_dict = {}

            if summary_result.personality_traits is not None:
                update_fields_dict["personality_traits"] = summary_result.personality_traits
            if summary_result.interest_topics is not None:
                update_fields_dict["interest_topics"] = summary_result.interest_topics
            if summary_result.motivation_triggers is not None:
                update_fields_dict["motivation_triggers"] = summary_result.motivation_triggers
            if summary_result.english_level is not None:
                update_fields_dict["english_level"] = summary_result.english_level

            if update_fields_dict:
                if longterm_mem:
                    for field, value in update_fields_dict.items():
                        setattr(longterm_mem, field, value)
                    longterm_mem.save(update_fields=list(update_fields_dict.keys()) + ["updated_time"])
                else:
                    LongtermMemory.objects.create(
                        conversation=conversation,
                        **update_fields_dict,
                    )
                memory_updated = True
                logger.info(
                    f"LongtermMemory 已更新 (conversation: {conversation_id}), "
                    f"更新字段: {list(update_fields_dict.keys())}"
                )

        # ---- Step 5: 发送响应 ----
        response_extra = {
            "conversation_id": conversation_id,
            "meet_count": conversation.meet_count,
            "memory_updated": memory_updated,
        }
        if summary_result:
            response_extra["update_reason"] = summary_result.update_reason
            if summary_result.personality_traits is not None:
                response_extra["personality_traits"] = summary_result.personality_traits
            if summary_result.interest_topics is not None:
                response_extra["interest_topics"] = summary_result.interest_topics
            if summary_result.english_level is not None:
                response_extra["english_level"] = summary_result.english_level

        _send_user_stop_response(
            device_id=device_id,
            status="success",
            message="对话已结束，记忆已更新" if memory_updated else "对话已结束",
            **response_extra,
        )

    except json.JSONDecodeError as e:
        logger.error(f"解析 user_stop_v2 消息 JSON 失败: {e}")
        if device_id:
            _send_user_stop_response(device_id, "error", f"JSON 解析失败: {str(e)}")
    except Exception as e:
        logger.error(f"处理 user_stop_v2 消息时出错: {e}", exc_info=True)
        if device_id:
            _send_user_stop_response(device_id, "error", f"处理失败: {str(e)}")
    finally:
        if lock_acquired and device_id:
            _release_lock(device_id, "user_stop")
