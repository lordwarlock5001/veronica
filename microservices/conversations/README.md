# Conversations service

Stores each user's chats in MongoDB: database `veronica`, collection **`veronica_conversations`**. The web UI reaches it only through the API gateway.

## Setup

```bash
cd microservices/conversations
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp config.example.json config.json   # MongoDB settings, and the same auth.jwt_secret as the gateway
python -m app.main                   # http://127.0.0.1:8004, docs at /docs
pytest                               # no database needed
```

Set `CONVERSATIONS_CONFIG_PATH` to load the config from elsewhere. Add `conversations_url` to the gateway's `services` (default `http://127.0.0.1:8004`).

## Privacy

- The service verifies the user's access token itself and scopes **every query by the token's user id**. There is no way to read, change or delete another user's chat, including as an admin.
- Admins can only wipe a user's conversations (`DELETE /by-user/{id}`, used by the admin service when an account is deleted). There is no admin read endpoint.
- Chat text is never logged, and validation errors never echo it back.
- The stored text is not encrypted by the application. Rely on MongoDB access control and disk encryption.

## Document

```js
{
  user_id: "6b1e9d690dd111646e70d5a4",   // owner, from the token
  id: "chat_2f1c...",                     // chosen by the client; unique per user
  title: "Say hello",
  createdAt: 1797170000000, updatedAt: 1797170005000,   // ms since epoch, as the UI uses them
  messages: [
    { id: "msg_...", role: "user", content: "Say hello in two words", createdAt: 1797170000000 },
    { id: "msg_...", role: "assistant", content: "Hello there", status: "done",
      modelId: "ollama-local", modelName: "Ollama llama3:8b", modelRef: "llama3:8b", source: "api", createdAt: 1797170001000 }
  ]
}
```

Indexes: `{user_id, id}` unique, and `{user_id, updatedAt: -1}`. Messages are embedded in the conversation. Unknown fields are dropped. Limits (config `limits`): 500 conversations per user, 1000 messages per conversation.

## Endpoints (all `/api/v1/conversations`, signed-in user)

| Method | Path | Description |
| --- | --- | --- |
| GET | `/` | The caller's conversations with messages, newest activity first (`skip`, `limit` up to 500, default 200) |
| GET | `/{id}` | One conversation |
| PUT | `/{id}` | Create or replace one (the whole conversation is sent). The last write wins if two tabs save |
| DELETE | `/{id}` | Delete one |
| DELETE | `/` | Delete all of the caller's conversations |
| DELETE | `/by-user/{user_id}` | Admin only, internal. Not exposed by the gateway |
