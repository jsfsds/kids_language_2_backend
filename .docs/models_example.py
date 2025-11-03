# models.py (可分为两个 app,我会在后面标注)

from django.db import models
import uuid

# ==================== APP 1: users_and_plans ====================

class User(models.Model):
    """用户表"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    device_id = models.CharField(max_length=100, unique=True, db_index=True)
    username = models.CharField(max_length=50, unique=True, db_index=True)
    password = models.CharField(max_length=255)  # 使用 Django 的密码哈希
    island_type = models.CharField(max_length=20, db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'user'
        indexes = [
            models.Index(fields=['device_id']),
            models.Index(fields=['island_type']),
        ]

    def __str__(self):
        return f"{self.username} ({self.device_id})"


class Dictionary(models.Model):
    """词典/词汇表"""
    id = models.BigAutoField(primary_key=True)
    dict_name = models.CharField(max_length=100, db_index=True)
    dict_num = models.IntegerField(default=0)
    cover_url = models.CharField(max_length=500, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    level = models.CharField(max_length=50, db_index=True, blank=True, null=True)
    updated_time = models.DateTimeField(auto_now=True)
    created_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'dictionaries'
        indexes = [
            models.Index(fields=['level']),
            models.Index(fields=['dict_name']),
        ]

    def __str__(self):
        return self.dict_name


class Word(models.Model):
    """单词表"""
    id = models.BigAutoField(primary_key=True)
    words = models.CharField(max_length=100, unique=True, db_index=True)
    created_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'words'

    def __str__(self):
        return self.words


class WordMeaning(models.Model):
    """单词释义表"""
    id = models.BigAutoField(primary_key=True)
    word = models.ForeignKey(Word, on_delete=models.CASCADE, related_name='meanings')
    part_of_speech = models.CharField(max_length=20)
    inner_id = models.SmallIntegerField()
    chinese_translation = models.TextField()
    created_time = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'words_meanings'
        unique_together = ['word', 'part_of_speech', 'inner_id']
        indexes = [
            models.Index(fields=['word']),
        ]

    def __str__(self):
        return f"{self.word.words} - {self.part_of_speech} - {self.chinese_translation}"


class DictWordMeaning(models.Model):
    """词典-单词-释义映射表"""
    id = models.BigAutoField(primary_key=True)
    dictionary = models.ForeignKey(Dictionary, on_delete=models.CASCADE, related_name='word_meanings')
    word = models.ForeignKey(Word, on_delete=models.CASCADE)
    meaning = models.ForeignKey(WordMeaning, on_delete=models.CASCADE)
    sort_order = models.IntegerField(default=0)
    is_key_meaning = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'dict_word_meanings'
        unique_together = ['dictionary', 'word', 'meaning']
        indexes = [
            models.Index(fields=['dictionary']),
            models.Index(fields=['word']),
            models.Index(fields=['dictionary', 'sort_order']),
        ]


class UserStudyPlan(models.Model):
    """用户学习计划"""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='study_plans')
    dictionary = models.ForeignKey(Dictionary, on_delete=models.CASCADE)
    is_activated = models.BooleanField(default=False, db_index=True)
    learned_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'user_study_plan'
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['dictionary']),
            models.Index(fields=['is_activated']),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.dictionary.dict_name}"


class UserOngoingPlan(models.Model):
    """用户当前学习计划详情(AI工作表)"""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='ongoing_words')
    plan = models.ForeignKey(UserStudyPlan, on_delete=models.CASCADE, related_name='words')
    words = models.CharField(max_length=100, db_index=True)
    part_of_speech = models.CharField(max_length=20)
    chinese_translation = models.TextField()
    is_learned = models.BooleanField(default=False, db_index=True)
    learned_time = models.DateTimeField(blank=True, null=True)
    is_reviewed = models.BooleanField(default=False, db_index=True)
    reviewed_typed = models.SmallIntegerField(default=0)
    reviewed_time = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'user_ongoing_plan'
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['plan']),
            models.Index(fields=['is_learned']),
            models.Index(fields=['is_reviewed']),
            models.Index(fields=['words']),
        ]


# ==================== APP 2: agent_system ====================

class Conversation(models.Model):
    """对话会话表"""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='conversations')
    device_id = models.CharField(max_length=100, db_index=True)
    object_name = models.CharField(max_length=100, db_index=True)
    object_identification = models.CharField(max_length=100, blank=True, null=True)
    conversation_summary = models.TextField(blank=True, null=True)
    island_type = models.CharField(max_length=20, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'conversations'
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['device_id']),
            models.Index(fields=['object_name']),
            models.Index(fields=['is_active']),
            models.Index(fields=['island_type']),
        ]


class LongTermMemory(models.Model):
    """长期记忆表"""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='memories')
    device_id = models.CharField(max_length=100, db_index=True)
    object_name = models.CharField(max_length=100)
    object_identification = models.CharField(max_length=100, blank=True, null=True)
    island_type = models.CharField(max_length=20)
    conversation_num = models.IntegerField(default=1)
    last_conversation_summary = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'long_term_memory'
        unique_together = ['user', 'device_id', 'island_type', 'object_name']
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['device_id']),
            models.Index(fields=['user', 'device_id', 'island_type', 'object_name']),
        ]


class Message(models.Model):
    """消息记录表"""
    SENDER_CHOICES = [
        ('ai', 'AI'),
        ('human', 'Human'),
    ]
    
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='messages')
    device_id = models.CharField(max_length=100)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=10, choices=SENDER_CHOICES, db_index=True)
    message = models.TextField()
    words_used = models.JSONField(blank=True, null=True)  # 存储为 JSON 数组
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'messages'
        indexes = [
            models.Index(fields=['conversation']),
            models.Index(fields=['user']),
            models.Index(fields=['sender']),
            models.Index(fields=['created_at']),
        ]


class PresetObjectIdentification(models.Model):
    """预设物体身份映射表"""
    id = models.BigAutoField(primary_key=True)
    island_type = models.CharField(max_length=20, db_index=True)
    object_name = models.CharField(max_length=100, db_index=True)
    object_identification = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)

    class Meta:
        db_table = 'preset_object_identification'
        unique_together = ['island_type', 'object_name']
        indexes = [
            models.Index(fields=['island_type']),
            models.Index(fields=['object_name']),
        ]


class AgentSystemPrompt(models.Model):
    """Agent 系统提示词配置"""
    id = models.BigAutoField(primary_key=True)
    island_type = models.CharField(max_length=20, unique=True)
    system_prompt_1 = models.TextField(blank=True, null=True)
    system_prompt_2 = models.TextField(blank=True, null=True)
    system_prompt_3 = models.TextField(blank=True, null=True)
    system_prompt_4 = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'agent_system_prompt'