"""
user_system 应用的 Models
包含用户、词典、单词、学习计划等相关模型
"""
from django.db import models
from django.contrib.auth.models import AbstractUser, BaseUserManager
import uuid


class UserManager(BaseUserManager):
    """自定义 User Manager，支持 UUID 主键"""
    
    def create_user(self, username, password=None, **extra_fields):
        if not username:
            raise ValueError('用户名必须提供')
        user = self.model(username=username, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user
    
    def create_superuser(self, username, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(username, password, **extra_fields)


class User(AbstractUser):
    """用户表 - 继承 AbstractUser"""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    device_id = models.CharField(max_length=100, unique=True, db_index=True, null=True, blank=True)
    island_type = models.CharField(max_length=20, db_index=True, blank=True, null=True)
    device_battery = models.DecimalField(max_digits=4, decimal_places=1, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    # 移除 AbstractUser 中的 username 唯一约束（如果需要允许重复用户名，但这里保持唯一）
    # 注意：AbstractUser 已经有 username, password, is_active, email 等字段
    
    objects = UserManager()
    
    class Meta:
        db_table = 'user'
        indexes = [
            models.Index(fields=['device_id']),
            models.Index(fields=['island_type']),
        ]
        verbose_name = '用户'
        verbose_name_plural = '用户'
    
    def __str__(self):
        return f"{self.username} ({self.device_id or 'No Device'})"


class Dictionary(models.Model):
    """词典/词汇表"""
    id = models.BigAutoField(primary_key=True)
    dict_name = models.CharField(max_length=100, db_index=True)
    dict_num = models.IntegerField(default=0)
    cover_url = models.CharField(max_length=500, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    island_num = models.IntegerField(default=0)
    updated_time = models.DateTimeField(auto_now=True)
    created_time = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'dictionaries'
        indexes = [
            models.Index(fields=['dict_name']),
        ]
        verbose_name = '词典'
        verbose_name_plural = '词典'
    
    def __str__(self):
        return self.dict_name


class Word(models.Model):
    """单词表"""
    id = models.BigAutoField(primary_key=True)
    words = models.CharField(max_length=100, unique=True, db_index=True)
    created_time = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'words'
        verbose_name = '单词'
        verbose_name_plural = '单词'
    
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
        verbose_name = '单词释义'
        verbose_name_plural = '单词释义'
    
    def __str__(self):
        return f"{self.word.words} - {self.part_of_speech} - {self.chinese_translation}"


class DictWordMeaning(models.Model):
    """词典-单词-释义映射表"""
    id = models.BigAutoField(primary_key=True)
    dictionary = models.ForeignKey(Dictionary, on_delete=models.CASCADE, related_name='word_meanings')
    word = models.ForeignKey(Word, on_delete=models.CASCADE)
    meaning = models.ForeignKey(WordMeaning, on_delete=models.CASCADE)
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'dict_word_meanings'
        unique_together = ['dictionary', 'word', 'meaning']
        indexes = [
            models.Index(fields=['dictionary']),
            models.Index(fields=['word']),
            models.Index(fields=['dictionary', 'sort_order']),
        ]
        verbose_name = '词典单词映射'
        verbose_name_plural = '词典单词映射'
    
    def __str__(self):
        return f"{self.dictionary.dict_name} - {self.word.words}"


class DictIsland(models.Model):
    """词典关卡表 - 定义词典中每个关卡包含哪些单词"""
    id = models.BigAutoField(primary_key=True)
    dictionary = models.ForeignKey(Dictionary, on_delete=models.CASCADE, related_name='islands')
    dict_word_meaning = models.ForeignKey(DictWordMeaning, on_delete=models.CASCADE, related_name='island_entries')
    island_inner_id = models.IntegerField(db_index=True)
    created_time = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'dict_island'
        indexes = [
            models.Index(fields=['dictionary']),
            models.Index(fields=['dict_word_meaning']),
            models.Index(fields=['island_inner_id']),
            models.Index(fields=['dictionary', 'island_inner_id']),
        ]
        verbose_name = '词典关卡'
        verbose_name_plural = '词典关卡'
    
    def __str__(self):
        return f"{self.dictionary.dict_name} - 关卡{self.island_inner_id}"


class UserStudyPlan(models.Model):
    """用户学习计划 - 每个岛屿一条记录"""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='study_plans')
    dictionary = models.ForeignKey(Dictionary, on_delete=models.CASCADE)
    island_inner_id = models.IntegerField(db_index=True, default=1)  # 岛屿序号 (1, 2, 3...)
    is_activated = models.BooleanField(default=False, db_index=True)
    is_locked = models.BooleanField(default=True)
    learned_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'user_study_plan'
        unique_together = ['user', 'dictionary', 'island_inner_id']  # 用户+字典+岛屿 唯一
        indexes = [
            models.Index(fields=['user']),
            models.Index(fields=['dictionary']),
            models.Index(fields=['island_inner_id']),
            models.Index(fields=['is_activated']),
            models.Index(fields=['is_locked']),
            models.Index(fields=['user', 'dictionary']),
        ]
        verbose_name = '用户学习计划'
        verbose_name_plural = '用户学习计划'
    
    def __str__(self):
        return f"{self.user.username} - {self.dictionary.dict_name} - 岛屿{self.island_inner_id}"


class UserOngoingPlan(models.Model):
    """用户当前学习计划详情(AI工作表)"""
    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='ongoing_words')
    plan = models.ForeignKey(UserStudyPlan, on_delete=models.CASCADE, related_name='words')
    dict_island = models.ForeignKey('DictIsland', on_delete=models.SET_NULL, null=True, blank=True, related_name='ongoing_words')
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
            models.Index(fields=['dict_island']),
            models.Index(fields=['is_learned']),
            models.Index(fields=['is_reviewed']),
            models.Index(fields=['words']),
        ]
        verbose_name = '用户学习计划详情'
        verbose_name_plural = '用户学习计划详情'
    
    def __str__(self):
        return f"{self.user.username} - {self.words}"
