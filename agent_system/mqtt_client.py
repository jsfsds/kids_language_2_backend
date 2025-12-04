"""
MQTT 客户端工具类
用于与硬件设备进行 MQTT 通信
"""
import paho.mqtt.client as mqtt
import json
import logging
import uuid
import threading
from concurrent.futures import ThreadPoolExecutor
from django.conf import settings

logger = logging.getLogger(__name__)

# 消息处理线程池（最大 10 个并发处理线程）
_message_executor = ThreadPoolExecutor(max_workers=10, thread_name_prefix="mqtt_handler_")


class MQTTClient:
    """MQTT 客户端单例类"""
    _instance = None
    _client = None
    _connected = False
    _connecting = False  # 防止重复连接
    _topic_handlers = {}  # 主题到处理函数的映射
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MQTTClient, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._client is None:
            self._initialize_client()
    
    def _initialize_client(self):
        """初始化 MQTT 客户端"""
        client_id = f"{settings.MQTT_CLIENT_ID_PREFIX}_{uuid.uuid4().hex[:8]}"
        
        self._client = mqtt.Client(
            client_id=client_id,
            protocol=mqtt.MQTTv5 if hasattr(mqtt, 'MQTTv5') else mqtt.MQTTv311
        )
        
        # 设置回调函数
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message
        self._client.on_publish = self._on_publish
        self._client.on_subscribe = self._on_subscribe
        
        # 设置用户名和密码（如果提供）
        if settings.MQTT_BROKER_USERNAME:
            self._client.username_pw_set(
                settings.MQTT_BROKER_USERNAME,
                settings.MQTT_BROKER_PASSWORD
            )
    
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        """连接回调"""
        if rc == 0:
            self._connected = True
            self._connecting = False
            logger.info(f"MQTT 客户端已连接到 {settings.MQTT_BROKER_HOST}:{settings.MQTT_BROKER_PORT}")
            
            # 连接成功后，重新订阅所有已注册的主题
            # 使用 list() 创建副本，避免在迭代时字典被修改导致 RuntimeError
            topics_to_subscribe = list(self._topic_handlers.items())
            for topic, callback in topics_to_subscribe:
                try:
                    result = self._client.subscribe(topic, qos=1)
                    if result[0] == mqtt.MQTT_ERR_SUCCESS:
                        logger.info(f"连接成功后重新订阅主题: {topic}")
                except Exception as e:
                    logger.error(f"重新订阅主题 {topic} 时出错: {e}")
        else:
            self._connected = False
            self._connecting = False
            logger.error(f"MQTT 连接失败，返回码: {rc}")
    
    def _on_disconnect(self, client, userdata, rc, properties=None):
        """断开连接回调"""
        self._connected = False
        logger.warning(f"MQTT 客户端已断开连接，返回码: {rc}")
    
    def _on_message(self, client, userdata, msg):
        """消息接收回调（支持主题路由，在线程池中异步处理）"""
        try:
            payload = msg.payload.decode('utf-8')
            topic = msg.topic
            logger.info(f"收到 MQTT 消息 - Topic: {topic}, Payload: {payload}")
            
            # 查找匹配的处理函数
            handler = self._topic_handlers.get(topic)
            if not handler:
                # 尝试通配符匹配
                handlers_to_check = list(self._topic_handlers.items())
                for pattern, handler_func in handlers_to_check:
                    if self._topic_matches(pattern, topic):
                        handler = handler_func
                        break
            
            if handler:
                # 在线程池中异步执行处理函数，实现并行处理
                _message_executor.submit(self._execute_handler, handler, topic, payload)
            else:
                logger.debug(f"未找到主题 {topic} 的处理函数")
        except Exception as e:
            logger.error(f"处理 MQTT 消息时出错: {e}", exc_info=True)
    
    def _execute_handler(self, handler, topic, payload):
        """在线程池中执行消息处理函数"""
        try:
            # 确保 Django 数据库连接在当前线程中可用
            from django.db import connection
            connection.ensure_connection()
            
            handler(topic, payload)
        except Exception as e:
            logger.error(f"执行 MQTT 消息处理函数时出错 (topic={topic}): {e}", exc_info=True)
        finally:
            # 关闭当前线程的数据库连接，避免连接泄漏
            from django.db import connection
            connection.close()
    
    def _topic_matches(self, pattern, topic):
        """检查主题是否匹配模式（支持 + 和 # 通配符）"""
        pattern_parts = pattern.split('/')
        topic_parts = topic.split('/')
        
        if len(pattern_parts) != len(topic_parts) and '#' not in pattern:
            return False
        
        for i, pattern_part in enumerate(pattern_parts):
            if pattern_part == '#':
                return True
            if pattern_part == '+':
                continue
            if i >= len(topic_parts) or pattern_part != topic_parts[i]:
                return False
        
        return True
    
    def _on_publish(self, client, userdata, mid, properties=None):
        """发布消息回调"""
        logger.debug(f"MQTT 消息已发布，消息ID: {mid}")
    
    def _on_subscribe(self, client, userdata, mid, granted_qos, properties=None):
        """订阅回调"""
        logger.info(f"MQTT 订阅成功，消息ID: {mid}, QoS: {granted_qos}")
    
    def connect(self):
        """连接到 MQTT Broker"""
        # 如果已经连接或正在连接，直接返回
        if self._connected:
            logger.debug("MQTT 客户端已连接，跳过重复连接")
            return
        
        if self._connecting:
            logger.debug("MQTT 客户端正在连接中，跳过重复连接")
            return
        
        try:
            self._connecting = True
            self._client.connect(
                settings.MQTT_BROKER_HOST,
                settings.MQTT_BROKER_PORT,
                settings.MQTT_KEEPALIVE
            )
            self._client.loop_start()
            logger.info("MQTT 客户端开始连接...")
        except Exception as e:
            self._connecting = False
            logger.error(f"MQTT 连接异常: {e}")
            raise
    
    def disconnect(self):
        """断开 MQTT 连接"""
        if self._connected:
            self._client.loop_stop()
            self._client.disconnect()
            logger.info("MQTT 客户端已断开连接")
    
    def publish(self, topic, payload, qos=1, retain=False):
        """
        发布消息
        
        Args:
            topic: 主题
            payload: 消息内容（字符串或字典，字典会自动转换为JSON）
            qos: 服务质量等级 (0, 1, 2)
            retain: 是否保留消息
        """
        if not self._connected:
            logger.warning("MQTT 客户端未连接，尝试连接...")
            self.connect()
        
        try:
            # 如果 payload 是字典，转换为 JSON
            if isinstance(payload, dict):
                payload = json.dumps(payload, ensure_ascii=False)
            
            result = self._client.publish(topic, payload, qos=qos, retain=retain)
            
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                logger.info(f"消息已发布到主题: {topic}")
                return True
            else:
                logger.error(f"发布消息失败，返回码: {result.rc}")
                return False
        except Exception as e:
            logger.error(f"发布 MQTT 消息时出错: {e}")
            return False
    
    def subscribe(self, topic, qos=1, callback=None):
        """
        订阅主题并注册处理函数
        
        Args:
            topic: 主题（支持通配符 # 和 +）
            qos: 服务质量等级
            callback: 消息处理函数，接收 (topic, payload) 参数
        """
        # 注册主题处理函数（无论是否连接都先注册）
        if callback:
            self._topic_handlers[topic] = callback
            logger.info(f"已注册主题 {topic} 的处理函数")
        
        # 如果未连接且未在连接中，尝试连接
        if not self._connected and not self._connecting:
            logger.warning("MQTT 客户端未连接，尝试连接...")
            self.connect()
        
        # 如果正在连接或已连接，尝试订阅
        # 注意：如果正在连接，订阅可能会失败，但没关系，我们会在连接成功后重试
        if self._connected:
            try:
                result = self._client.subscribe(topic, qos=qos)
                
                if result[0] == mqtt.MQTT_ERR_SUCCESS:
                    logger.info(f"已订阅主题: {topic}")
                    return True
                else:
                    logger.error(f"订阅主题失败，返回码: {result[0]}")
                    return False
            except Exception as e:
                logger.error(f"订阅 MQTT 主题时出错: {e}")
                return False
        else:
            # 如果正在连接，记录日志，订阅会在连接成功后自动处理
            logger.info(f"MQTT 正在连接中，主题 {topic} 将在连接成功后订阅")
            return True
    
    def unsubscribe(self, topic):
        """取消订阅主题并移除处理函数"""
        if self._connected:
            self._client.unsubscribe(topic)
            # 移除处理函数
            if topic in self._topic_handlers:
                del self._topic_handlers[topic]
            logger.info(f"已取消订阅主题: {topic}")
    
    @property
    def is_connected(self):
        """检查是否已连接"""
        return self._connected


# 全局 MQTT 客户端实例
mqtt_client = MQTTClient()

