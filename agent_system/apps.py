from django.apps import AppConfig
import logging
import os

logger = logging.getLogger(__name__)

# 全局标志，防止重复初始化
_initialized = False


class AgentSystemConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "agent_system"
    
    def ready(self):
        """应用启动时执行"""
        global _initialized
        
        # 防止重复初始化（Django开发服务器会重载导致ready()被调用多次）
        if _initialized:
            logger.debug("Agent System 应用已初始化，跳过重复初始化")
            return
        
        # 只在主进程中初始化（Django开发服务器会启动两个进程）
        # RUN_MAIN='true' 表示这是主进程（处理请求的进程）
        # 重载进程的 RUN_MAIN 为 None，主进程的 RUN_MAIN 为 'true'
        run_main = os.environ.get('RUN_MAIN')
        
        # 如果是在开发服务器环境中，只允许主进程初始化
        # 如果 RUN_MAIN 不是 'true'，说明是重载进程或其他情况，跳过
        if run_main != 'true':
            # 开发服务器的重载进程或首次启动时的重载进程
            logger.debug(f"跳过非主进程初始化 (RUN_MAIN={run_main})")
            return
        
        try:
            from .mqtt_client import mqtt_client
            from .mqtt_handlers import (
                handle_device_agent_type, 
                handle_device_object_detected,
                handle_device_user_response,
                handle_device_user_stop
            )
            
            # 连接 MQTT Broker
            try:
                mqtt_client.connect()
                logger.info("MQTT 客户端连接成功")
            except Exception as e:
                logger.error(f"MQTT 客户端连接失败: {e}")
                return
            
            # 订阅主题并注册处理函数
            # 订阅设备 agent_type 主题
            mqtt_client.subscribe(
                topic="device/agent_type",
                qos=1,
                callback=handle_device_agent_type
            )
            
            # 订阅设备物体识别主题
            mqtt_client.subscribe(
                topic="device/object_detected",
                qos=1,
                callback=handle_device_object_detected
            )
            
            # 订阅设备用户响应主题
            mqtt_client.subscribe(
                topic="device/user_response",
                qos=1,
                callback=handle_device_user_response
            )
            
            # 订阅设备用户停止对话主题
            mqtt_client.subscribe(
                topic="device/user_stop",
                qos=1,
                callback=handle_device_user_stop
            )
            
            _initialized = True
            logger.info("Agent System 应用已初始化，MQTT 主题订阅完成")
            
            # 启动定时任务（每30分钟检查一次复习状态）
            try:
                from .scheduled_tasks import start_scheduled_tasks
                start_scheduled_tasks()
                logger.info("定时任务已启动")
            except Exception as e:
                logger.error(f"启动定时任务时出错: {e}", exc_info=True)
                
        except Exception as e:
            logger.error(f"初始化 Agent System 应用时出错: {e}")
