"""
MQTT 消息处理器
处理来自硬件设备的各种 MQTT 消息
"""
import json
import logging
from django.db import transaction
from user_system.models import User
from .mqtt_client import mqtt_client

logger = logging.getLogger(__name__)


def _send_response(device_id, status, message, island_type=None):
    """
    发送MQTT响应消息
    
    Args:
        device_id: 设备ID
        status: 状态码 ('success' 或 'error')
        message: 响应消息
        island_type: 更新后的island_type（可选）
    """
    response_topic = f"server/device/{device_id}/agent_type/response"
    response_data = {
        "status": status,
        "message": message,
        "device_id": device_id
    }
    
    if island_type:
        response_data["island_type"] = island_type
    
    try:
        mqtt_client.publish(response_topic, response_data, qos=1)
        logger.info(f"已发送响应消息到 {response_topic}: {status}")
    except Exception as e:
        logger.error(f"发送响应消息失败: {e}")


def handle_device_agent_type(topic, payload):
    """
    处理设备 agent_type 消息
    
    主题: device/agent_type
    消息格式: {"device_id": "string", "island_type": "string"}
    
    响应主题: server/device/{device_id}/agent_type/response
    响应格式: {
        "status": "success" | "error",
        "message": "string",
        "device_id": "string",
        "island_type": "string" (仅在成功时包含)
    }
    """
    device_id = None
    island_type = None
    
    try:
        # 解析 JSON 消息
        data = json.loads(payload)
        device_id = data.get('device_id')
        island_type = data.get('island_type')
        
        if not device_id:
            logger.error("收到 device/agent_type 消息，但缺少 device_id")
            _send_response("unknown", "error", "缺少 device_id 字段")
            return
        
        if not island_type:
            logger.error(f"收到 device/agent_type 消息，但缺少 island_type (device_id: {device_id})")
            _send_response(device_id, "error", "缺少 island_type 字段")
            return
        
        # 查找绑定该 device_id 的用户
        try:
            with transaction.atomic():
                user = User.objects.get(device_id=device_id)
                user.island_type = island_type
                user.save()
                logger.info(f"已更新用户 {user.username} (device_id: {device_id}) 的 island_type 为 {island_type}")
                # 发送成功响应
                _send_response(device_id, "success", f"island_type 已更新为 {island_type}", island_type)
        except User.DoesNotExist:
            logger.warning(f"收到 device/agent_type 消息，但未找到绑定 device_id={device_id} 的用户")
            _send_response(device_id, "error", f"未找到绑定 device_id={device_id} 的用户")
        except Exception as e:
            logger.error(f"更新用户 island_type 时出错: {e}")
            _send_response(device_id, "error", f"更新失败: {str(e)}")
            
    except json.JSONDecodeError as e:
        logger.error(f"解析 device/agent_type 消息 JSON 失败: {e}, 原始消息: {payload}")
        if device_id:
            _send_response(device_id, "error", f"JSON 解析失败: {str(e)}")
        else:
            _send_response("unknown", "error", f"JSON 解析失败: {str(e)}")
    except Exception as e:
        logger.error(f"处理 device/agent_type 消息时出错: {e}")
        if device_id:
            _send_response(device_id, "error", f"处理消息时出错: {str(e)}")
        else:
            _send_response("unknown", "error", f"处理消息时出错: {str(e)}")

