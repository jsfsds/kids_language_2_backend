在这个接口中，MQTT主题: device/user_response
开发板发送的字段格式为(conversation_id，device_id，human_audio_message用户说的消息和词语)：
{
    "human_audio_message": "xxxx",
    "device_id": "asda2",
    "conversation_id": x,
    "verb": null,
    "noun": {
        "word": "apple",
        "chinese_translation": "苹果"
    },
    "adjective": {
        "word": "big",
        "chinese_translation": "大的"
    },
    "exclamation": null,
    "discourse_marker": null,
    "adverb": null
}

后端在收到信息后，首先会将"human_audio_message"和所有单词，传入一个小agent （如果这段消息中没有单词，即所有词性都是null，就绕过这个agent，直接进入下一环节）

这个小agent和当前agent完全独立分离，用于判断儿童在这次说话中，是否掌握了对应单词
这个我希望你不要写在agent_service.py，而是另开一个文件（或者我建议你开一个文件夹，把agent_service移动进去，再把相关文件的引用代码加以修改，之后文件夹中另创建一个py文件用于实现这个小agent的功能）
同样，这个小agent也用langchain实现，但完全不用这么复杂
只需要static的system_prompt，这个prompt会要求：
1. 要求大模型根据用户的语音文本消息，判断用户是否掌握了请求中包含的单词
2. 要求agent一定要按照一个固定的格式输出，便于后端检测

最后agent产出的格式可以是：
"verb": null,
    "noun": {
        "word": "apple",
        "chinese_translation": "苹果"
        “is_passed”:false
    },
    "adjective": {
        "word": "big",
        "chinese_translation": "大的"
        “is_passed”:true
    },
    "exclamation": null,
    "discourse_marker": null,
    "adverb": null
这样就是表示，apple-苹果-noun 用户掌握不熟练，big-大的-adjecetive用户掌握熟练了

然后，后端会将pass的单词+chinese_translation + part_of_speech（词性），一起去查询 user_ongoing_plan这个数据库，把pass的 is_learned设置为true，再把它的reviewed_typed设置为1（这里提一下，如果发现一个pass的单词的is_learned已经为true，同时它的reviewed_typed应该是1，就把它的reviewed_typed设置为2，同时把它的is_reviewed设置为true），没有pass不用管，但是要查询（后面会说为什么）

之后，类似接口I，我们也会组成learning_requirement这个字段后续传给agent，有以下情况：

1. 存在没有pass的单词（根据查询出的单词is_learned和is_reviewed状态，判断是待学习还是待复习的），则learning_requirement为（我写的比较潦草，你可以参考接口“I”中写的）：
- 待学习 单词xx（同接口I，需要标注中文翻译和词性 或者没）
- 待复习 单词xx（同接口I，需要标注中文翻译和词性 或者没）
指令：在对话中自然融入上述词汇。如强行融入会影响对话流畅度则跳过。使用的词汇需在回复末尾的"used_words"字段中列出，同时必须包含对应的"part_of_speech"和"chinese_translation"字段。

2. 所有单词都pass了 或 3. 本次没有需要学习的单词（就是我刚刚说的跳过） ： 直接整合入接口“I”的learning_requirement合成路径：

在完成这一步后，后端会根据conversation_id，直接去“conversations”表查询id，获得以下内容：
device_id, island_type, object_identification, object_name, 

然后根据island_type,去”agent_system_prompt“表中，查询以下字段
system_prompt_1, system_prompt_2, system_prompt_3, system_prompt_4

然后根据device_id + user_id + object_name + island_type（注意着四个必须全一样），去  "long_term_memory"表中查询获取到 conversation_num，last_conversation_summary

is_first_talk设置为false

在以上处理过后，在进入agent之前，后端处理好，准备提供给它的字段有：
conversation_id, device_id, island_type, object_identification, object_name, learning_requirements，system_prompt_1, system_prompt_2, system_prompt_3, system_prompt_4，conversation_num，last_conversation_summary和is_first_talk

到这里，和接口I类似，我们也会把以上信息（以及单词是否pass的信息，通过mqtt告诉开发板）

后续流程同接口I的agent一致（也是使用agent_service.py）后续接口的返回内容和格式也是一模一样的