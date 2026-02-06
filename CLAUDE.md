# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a backend Django REST API for a children's second language learning platform. The system integrates AI-powered conversational agents with physical educational toys via MQTT communication. Children learn English through interactive conversations with AI agents set in a fantasy world theme ("Little Kingdom" with 5 learning islands).

## Common Commands

### Development
```bash
# Run development server
python manage.py runserver

# Apply database migrations
python manage.py migrate

# Create superuser for admin access
python manage.py createsuperuser

# Run tests
python manage.py test
```

### Code Quality
```bash
# Format code
black .

# Lint code
flake8 .
```

### Production
```bash
# Start with Gunicorn (production)
gunicorn -c kids_language_2/gunicorn_config.py kids_language_2.wsgi:application
```

## Architecture

### Django Apps Structure

**user_system/** - User management and learning data
- Models: User, Dictionary, Word, UserStudyPlan, UserOngoingPlan
- API views for user CRUD, learning plan management
- Vocabulary dictionary with hierarchical structure (Dictionary → Word → WordMeaning)

**agent_system/** - AI agents and MQTT communication
- `agent_service.py` - Main agent orchestration using LangChain/LangGraph
- `mqtt_client.py` - MQTT connection management (paho-mqtt)
- `mqtt_handlers.py` - MQTT message processing with device-level locking
- `agents/` - Individual agent implementations:
  - `conversation_summary_agent.py` - Generates Chinese summaries for parents
  - `word_mastery_agent.py` - Evaluates vocabulary mastery from child responses
- Models: Conversation, Message, LongTermMemory, PresetObjectIdentification

### Agent System Design

Three-layer agent architecture:
1. **Main Conversation Agent** - Generates English conversations based on child's learning plan and island type
2. **Word Mastery Agent** - Assesses child's responses for vocabulary mastery
3. **Conversation Summary Agent** - Creates Chinese summaries for parent review

Key architectural principles:
- Agents do NOT query the database directly - all data passed via structured inputs
- All agents use Pydantic models for structured JSON responses
- PostgreSQL Checkpointer for LangGraph conversation state persistence
- LangGraph state machines for agent orchestration

### MQTT Communication

**Subscribed topics (device → server):**
- `device/agent_type` - Device announces agent type
- `device/object_detected` - Trigger conversation when object scanned
- `device/user_response` - Child's voice/text response
- `device/user_stop` - User stops conversation

**Response topics (server → device):**
- `server/device/{device_id}/{topic}/response`

The MQTT client in `agent_system/mqtt_client.py` connects on Django app startup and maintains a persistent connection to EMQX broker.

### Fantasy World Theme

The "Little Kingdom" concept is central to the system:
- 5 islands represent different learning stages (island_type in User model)
- System prompts dynamically generated based on island type
- Object identification uses `PresetObjectIdentification` model to map real objects to fantasy identities
- Progress tracking tied to island completion

## External Services

**PostgreSQL** (port 5432)
- Database: `kids_language_db`
- Schema managed via Django migrations
- Also used as PostgreSQL Checkpointer for LangGraph

**EMQX** (port 1883 for TCP, 8083 for WebSocket)
- MQTT broker for device communication
- Default credentials: admin/public (change in production)
- Web UI at http://localhost:18083

**Siliconflow API** (DeepSeek-V3.1 model)
- Base URL: https://api.siliconflow.cn/v1
- API key required in `SILICONFLOW_API_KEY`

**LangSmith** (optional)
- Monitoring/tracing for LangChain
- Configure via `LANGSMITH_API_KEY` if needed

## Environment Configuration

Required `.env` variables:
```
DB_ENGINE=django.db.backends.postgresql
DB_NAME=kids_language_db
DB_USER=postgres
DB_PASSWORD=your_password
DB_HOST=localhost
DB_PORT=5432

MQTT_BROKER_HOST=localhost
MQTT_BROKER_PORT=1883
MQTT_BROKER_USERNAME=
MQTT_BROKER_PASSWORD=

SILICONFLOW_API_KEY=your_api_key
SILICONFLOW_API_BASE=https://api.siliconflow.cn/v1

DB_URI=postgresql://postgres:password@localhost:5432/kids_language_db?sslmode=disable

SECRET_KEY=your_secret_key
DEBUG=True/False
ALLOWED_HOSTS=localhost,127.0.0.1
```

## Development Notes

- The MQTT client connects automatically when Django app starts - check logs for "MQTT 客户端已连接"
- Agent system uses structured Pydantic outputs exclusively - do not add unstructured LLM responses
- Long-term memory records are created on first conversation interaction (not an error if missing initially)
- Fantasy object identities map to real objects via `PresetObjectIdentification` model
- User's current island and study plan determine conversation content and difficulty

## API Documentation

- User System API: `.docs/APIdoc/user_API.md`
- Agent System API: `.docs/APIdoc/agent_API.md`
