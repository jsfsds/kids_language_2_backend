"""
MQTT 消息处理器 (v2)
处理来自硬件设备的 MQTT 消息
当前仅实现 agent_type（chapter_type 更新）接口
"""
import json
import logging
import threading
from django.db import transaction
from user_system.models import User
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
