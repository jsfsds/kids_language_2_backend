"""
MQTT 消息处理器
处理来自硬件设备的各种 MQTT 消息
"""
import json
import logging
from django.db import transaction
from user_system.models import User, UserStudyPlan, UserOngoingPlan
from .models import Conversation, LongTermMemory, PresetObjectIdentification, AgentSystemPrompt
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


def _send_object_detected_response(device_id, status, message, agent_data=None):
    """
    发送物体识别响应消息
    
    Args:
        device_id: 设备ID
        status: 状态码 ('success' 或 'error')
        message: 响应消息
        agent_data: 准备给agent的数据（仅在成功时包含）
    """
    response_topic = f"server/device/{device_id}/object_detected/response"
    response_data = {
        "status": status,
        "message": message,
        "device_id": device_id
    }
    
    if agent_data:
        response_data["agent_data"] = agent_data
    
    try:
        mqtt_client.publish(response_topic, response_data, qos=1)
        logger.info(f"已发送物体识别响应消息到 {response_topic}: {status}")
    except Exception as e:
        logger.error(f"发送物体识别响应消息失败: {e}")


def _generate_learning_requirements(user_id):
    """
    生成学习需求字符串
    
    Args:
        user_id: 用户ID
        
    Returns:
        str: 学习需求字符串
    """
    try:
        # 查询是否有激活的学习计划
        activated_plan = UserStudyPlan.objects.filter(
            user_id=user_id,
            is_activated=True
        ).first()
        
        if not activated_plan:
            # 1.4-1: 没有激活的学习计划
            return "当前没有正在进行的单词学习计划，和儿童进行英语自然对话即可，无需针对性使用词汇。"
        
        # 查询待学习词语（is_learned=False）
        words_to_learn = UserOngoingPlan.objects.filter(
            plan_id=activated_plan.id,
            is_learned=False
        ).values_list('words', flat=True).distinct()
        
        # 查询待复习词语（reviewed_typed=1）
        words_to_review = UserOngoingPlan.objects.filter(
            plan_id=activated_plan.id,
            reviewed_typed=1
        ).values_list('words', flat=True).distinct()
        
        words_to_learn_list = list(words_to_learn)
        words_to_review_list = list(words_to_review)
        
        # 1.4-2: 既有待学习词语，也有待复习词语
        if words_to_learn_list and words_to_review_list:
            return f"""词汇状态：
- 待学习：{','.join(words_to_learn_list)}
- 待复习：{','.join(words_to_review_list)}
指令：在对话中自然融入1-2个上述词汇，优先使用待复习词汇。如强行融入会影响对话流畅度则跳过。使用的词汇需在回复末尾的"used_words"字段中列出。"""
        
        # 1.4-3: 只有待学习词语，没有待复习词语
        if words_to_learn_list and not words_to_review_list:
            return f"""词汇状态：
- 待学习：{','.join(words_to_learn_list)}
- 没有待复习的词语
指令：在对话中自然融入1-2个待学习词汇。如强行融入会影响对话流畅度则跳过。使用的词汇需在回复末尾的"used_words"字段中列出。"""
        
        # 1.4-4: 没有待学习词语，只有待复习词语
        if not words_to_learn_list and words_to_review_list:
            return f"""词汇状态：
- 没有待学习的词语
- 待复习：{','.join(words_to_review_list)}
指令：在对话中自然融入1-2个待复习词汇。如强行融入会影响对话流畅度则跳过。使用的词汇需在回复末尾的"used_words"字段中列出。"""
        
        # 1.4-5: 全部掌握
        return "进行自然对话即可，无需针对性使用词汇。"
        
    except Exception as e:
        logger.error(f"生成学习需求时出错: {e}")
        return "进行自然对话即可，无需针对性使用词汇。"


def handle_device_object_detected(topic, payload):
    """
    处理设备物体识别消息（步骤I - 数据处理部分）
    
    主题: device/object_detected
    消息格式: {
        "device_id": "string",
        "object_name": "string"
    }
    
    响应主题: server/device/{device_id}/object_detected/response
    响应格式: {
        "status": "success" | "error",
        "message": "string",
        "device_id": "string",
        "agent_data": {
            "conversation_id": int,
            "device_id": "string",
            "island_type": "string",
            "object_identification": "string" | null,
            "object_name": "string",
            "learning_requirements": "string",
            "system_prompt_1": "string" | null,
            "system_prompt_2": "string" | null,
            "system_prompt_3": "string" | null,
            "system_prompt_4": "string" | null,
            "conversation_num": int,
            "last_conversation_summary": "string" | null
        } (仅在成功时包含)
    }
    """
    device_id = None
    object_name = None
    
    try:
        # 解析 JSON 消息
        data = json.loads(payload)
        device_id = data.get('device_id')
        object_name = data.get('object_name')
        
        if not device_id:
            logger.error("收到 device/object_detected 消息，但缺少 device_id")
            _send_object_detected_response("unknown", "error", "缺少 device_id 字段")
            return
        
        if not object_name:
            logger.error(f"收到 device/object_detected 消息，但缺少 object_name (device_id: {device_id})")
            _send_object_detected_response(device_id, "error", "缺少 object_name 字段")
            return
        
        with transaction.atomic():
            # 1.1 根据device_id查询user（user_id, island_type）
            try:
                user = User.objects.get(device_id=device_id)
                user_id = user.id
                island_type = user.island_type or ""
            except User.DoesNotExist:
                logger.warning(f"收到 device/object_detected 消息，但未找到绑定 device_id={device_id} 的用户")
                _send_object_detected_response(device_id, "error", f"未找到绑定 device_id={device_id} 的用户")
                return
            
            if not island_type:
                logger.warning(f"用户 {user.username} (device_id: {device_id}) 的 island_type 为空")
                _send_object_detected_response(device_id, "error", "用户的 island_type 未设置")
                return
            
            # 1.1 根据object_name和island_type查询preset_object_identification
            object_identification = None
            description = None
            try:
                preset = PresetObjectIdentification.objects.get(
                    island_type=island_type,
                    object_name=object_name
                )
                object_identification = preset.object_identification
                description = preset.description
                logger.info(f"找到预设身份映射: {island_type}/{object_name} -> {object_identification}")
            except PresetObjectIdentification.DoesNotExist:
                logger.info(f"未找到预设身份映射: {island_type}/{object_name}，将保持 object_identification 为空")
            
            # 1.2 在conversations表中创建新记录
            conversation = Conversation.objects.create(
                user_id=user_id,
                device_id=device_id,
                island_type=island_type,
                object_identification=object_identification,
                object_name=object_name,
                conversation_summary=None,
                is_active=True
            )
            conversation_id = conversation.id
            logger.info(f"创建新对话会话: conversation_id={conversation_id}, object_name={object_name}")
            
            # 1.3 查询/更新long_term_memory表
            conversation_num = 1
            last_conversation_summary = None
            
            try:
                memory = LongTermMemory.objects.get(
                    user_id=user_id,
                    device_id=device_id,
                    island_type=island_type,
                    object_name=object_name
                )
                # 已有记录，更新conversation_num
                memory.conversation_num += 1
                conversation_num = memory.conversation_num
                last_conversation_summary = memory.last_conversation_summary
                
                # 如果object_identification不为空，更新conversation中的object_identification
                if object_identification:
                    conversation.object_identification = object_identification
                    conversation.save()
                    memory.object_identification = object_identification
                
                memory.save()
                logger.info(f"更新长期记忆: conversation_num={conversation_num}")
            except LongTermMemory.DoesNotExist:
                # 没有记录，创建新记录
                memory = LongTermMemory.objects.create(
                    user_id=user_id,
                    device_id=device_id,
                    island_type=island_type,
                    object_name=object_name,
                    object_identification=object_identification,
                    conversation_num=1,
                    last_conversation_summary=None
                )
                logger.info(f"创建新长期记忆记录: conversation_num=1")
            
            # 1.4 生成learning_requirements
            learning_requirements = _generate_learning_requirements(user_id)
            logger.info(f"生成学习需求: {learning_requirements[:100]}...")
            
            # 1.5 根据island_type查询agent_system_prompt
            system_prompt_1 = None
            system_prompt_2 = None
            system_prompt_3 = None
            system_prompt_4 = None
            
            try:
                prompt_config = AgentSystemPrompt.objects.get(island_type=island_type)
                system_prompt_1 = prompt_config.system_prompt_1
                system_prompt_2 = prompt_config.system_prompt_2
                system_prompt_3 = prompt_config.system_prompt_3
                system_prompt_4 = prompt_config.system_prompt_4
                logger.info(f"找到系统提示词配置: island_type={island_type}")
            except AgentSystemPrompt.DoesNotExist:
                logger.warning(f"未找到系统提示词配置: island_type={island_type}")
            
            # 准备给agent的数据
            agent_data = {
                "conversation_id": conversation_id,
                "device_id": device_id,
                "island_type": island_type,
                "object_identification": object_identification,
                "object_name": object_name,
                "learning_requirements": learning_requirements,
                "system_prompt_1": system_prompt_1,
                "system_prompt_2": system_prompt_2,
                "system_prompt_3": system_prompt_3,
                "system_prompt_4": system_prompt_4,
                "conversation_num": conversation_num,
                "last_conversation_summary": last_conversation_summary
            }
            
            # 发送成功响应
            _send_object_detected_response(
                device_id,
                "success",
                "物体识别处理成功，数据已准备完成",
                agent_data
            )
            
            logger.info(f"物体识别处理完成: conversation_id={conversation_id}, object_name={object_name}")
            
    except json.JSONDecodeError as e:
        logger.error(f"解析 device/object_detected 消息 JSON 失败: {e}, 原始消息: {payload}")
        if device_id:
            _send_object_detected_response(device_id, "error", f"JSON 解析失败: {str(e)}")
        else:
            _send_object_detected_response("unknown", "error", f"JSON 解析失败: {str(e)}")
    except Exception as e:
        logger.error(f"处理 device/object_detected 消息时出错: {e}", exc_info=True)
        if device_id:
            _send_object_detected_response(device_id, "error", f"处理消息时出错: {str(e)}")
        else:
            _send_object_detected_response("unknown", "error", f"处理消息时出错: {str(e)}")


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

