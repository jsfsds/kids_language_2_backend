from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import (
    User,
    Dictionary,
    Word,
    WordMeaning,
    DictWordMeaning,
    DictIsland,
    UserStudyPlan,
    UserOngoingPlan,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """用户管理"""
    list_display = ['username', 'device_id', 'island_type', 'is_active', 'created_at']
    list_filter = ['is_active', 'island_type', 'created_at']
    search_fields = ['username', 'device_id', 'email']
    readonly_fields = ['id', 'created_at', 'date_joined', 'last_login']
    
    fieldsets = BaseUserAdmin.fieldsets + (
        ('扩展信息', {
            'fields': ('device_id', 'island_type', 'created_at')
        }),
    )
    
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ('扩展信息', {
            'fields': ('device_id', 'island_type')
        }),
    )


@admin.register(Dictionary)
class DictionaryAdmin(admin.ModelAdmin):
    """词典管理"""
    list_display = ['dict_name', 'dict_num', 'island_num', 'created_time', 'updated_time']
    list_filter = ['created_time']
    search_fields = ['dict_name', 'description']
    readonly_fields = ['id', 'created_time', 'updated_time']


@admin.register(Word)
class WordAdmin(admin.ModelAdmin):
    """单词管理"""
    list_display = ['words', 'created_time']
    search_fields = ['words']
    readonly_fields = ['id', 'created_time']


@admin.register(WordMeaning)
class WordMeaningAdmin(admin.ModelAdmin):
    """单词释义管理"""
    list_display = ['word', 'part_of_speech', 'inner_id', 'chinese_translation']
    list_filter = ['part_of_speech']
    search_fields = ['word__words', 'chinese_translation']
    readonly_fields = ['id', 'created_time']


@admin.register(DictWordMeaning)
class DictWordMeaningAdmin(admin.ModelAdmin):
    """词典单词映射管理"""
    list_display = ['dictionary', 'word', 'meaning', 'sort_order']
    list_filter = ['dictionary']
    search_fields = ['dictionary__dict_name', 'word__words']
    readonly_fields = ['id', 'created_at']


@admin.register(DictIsland)
class DictIslandAdmin(admin.ModelAdmin):
    """词典关卡管理"""
    list_display = ['dictionary', 'island_inner_id', 'dict_word_meaning', 'created_time']
    list_filter = ['dictionary', 'island_inner_id']
    search_fields = ['dictionary__dict_name']
    readonly_fields = ['id', 'created_time']


@admin.register(UserStudyPlan)
class UserStudyPlanAdmin(admin.ModelAdmin):
    """用户学习计划管理"""
    list_display = ['user', 'dictionary', 'island_inner_id', 'is_activated', 'is_locked', 'learned_percentage', 'created_at', 'updated_at']
    list_filter = ['is_activated', 'is_locked', 'dictionary', 'created_at']
    search_fields = ['user__username', 'dictionary__dict_name']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(UserOngoingPlan)
class UserOngoingPlanAdmin(admin.ModelAdmin):
    """用户学习计划详情管理"""
    list_display = ['user', 'plan', 'dict_island', 'words', 'part_of_speech', 'is_learned', 'is_reviewed', 'created_at']
    list_filter = ['is_learned', 'is_reviewed', 'part_of_speech', 'dict_island', 'created_at']
    search_fields = ['user__username', 'words', 'chinese_translation']
    readonly_fields = ['id', 'created_at', 'updated_at']
