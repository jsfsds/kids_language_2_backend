"""
user_system 应用的序列化器
"""
from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from .models import User, Dictionary


class UserRegisterSerializer(serializers.ModelSerializer):
    """用户注册序列化器"""
    password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
        style={'input_type': 'password'}
    )
    password_confirmed = serializers.CharField(
        write_only=True,
        required=True,
        style={'input_type': 'password'}
    )
    
    class Meta:
        model = User
        fields = ['username', 'password', 'password_confirmed']
    
    def validate(self, attrs):
        """验证密码确认"""
        if attrs['password'] != attrs['password_confirmed']:
            raise serializers.ValidationError({
                "password_confirmed": "两次输入的密码不一致"
            })
        return attrs
    
    def create(self, validated_data):
        """创建用户"""
        validated_data.pop('password_confirmed')
        user = User.objects.create_user(
            username=validated_data['username'],
            password=validated_data['password']
        )
        return user


class UserLoginSerializer(serializers.Serializer):
    """用户登录序列化器"""
    username = serializers.CharField(required=True)
    password = serializers.CharField(
        required=True,
        write_only=True,
        style={'input_type': 'password'}
    )


class DeviceBindSerializer(serializers.Serializer):
    """设备绑定序列化器"""
    device_id = serializers.CharField(max_length=100, required=True)


class DictionarySerializer(serializers.ModelSerializer):
    """词典序列化器"""
    class Meta:
        model = Dictionary
        fields = ['id', 'dict_name', 'dict_num', 'cover_url', 'description', 'chapter_num']


class WordMeaningSerializer(serializers.Serializer):
    """单词释义序列化器"""
    part_of_speech = serializers.CharField()
    chinese_translation = serializers.CharField()
    sort_order = serializers.IntegerField()


class DictWordDetailSerializer(serializers.Serializer):
    """字典单词详情序列化器（合并同一单词的不同含义）"""
    word = serializers.CharField()
    meanings = WordMeaningSerializer(many=True)


class StudyPlanSelectSerializer(serializers.Serializer):
    """选择学习计划序列化器"""
    dict_id = serializers.IntegerField(required=True)


class StudyPlanDeleteSerializer(serializers.Serializer):
    """删除学习计划序列化器"""
    plan_id = serializers.IntegerField(required=True)


class OngoingPlanMeaningSerializer(serializers.Serializer):
    """学习计划单词释义序列化器"""
    part_of_speech = serializers.CharField()
    chinese_translation = serializers.CharField()
    learned_type = serializers.CharField()  # 原 is_learned / is_reviewed → learned_type
    is_frozen = serializers.BooleanField()  # 新增


class StudyPlanProgressSerializer(serializers.Serializer):
    """学习计划进度序列化器"""
    word = serializers.CharField()
    meanings = OngoingPlanMeaningSerializer(many=True)
