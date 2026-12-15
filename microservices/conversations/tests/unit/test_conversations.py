from tests.conftest import chat, token

ALICE, BOB, ADMIN = token("alice"), token("bob"), token("root", True)
URL = "/api/v1/conversations"


async def test_requires_a_valid_access_token(client):
    assert (await client.get(URL)).status_code == 401
    assert (await client.get(URL, headers=token("alice", type_="refresh"))).status_code == 401
    assert (await client.put(f"{URL}/c1", json=chat())).status_code == 401


async def test_save_load_list_delete(client):
    assert (await client.put(f"{URL}/chat_1", json=chat("First", updated=1000), headers=ALICE)).status_code == 200
    assert (await client.put(f"{URL}/chat_2", json=chat("Second", updated=2000), headers=ALICE)).status_code == 200

    body = (await client.get(URL, headers=ALICE)).json()
    assert body["total"] == 2 and [c["id"] for c in body["items"]] == ["chat_2", "chat_1"]  # newest activity first
    assert body["items"][0]["messages"][0]["modelRef"] == "llama3:8b"

    assert (await client.get(f"{URL}/chat_1", headers=ALICE)).json()["title"] == "First"
    # PUT replaces
    await client.put(f"{URL}/chat_1", json=chat("Renamed", n=3), headers=ALICE)
    got = (await client.get(f"{URL}/chat_1", headers=ALICE)).json()
    assert got["title"] == "Renamed" and len(got["messages"]) == 3

    assert (await client.delete(f"{URL}/chat_1", headers=ALICE)).status_code == 204
    assert (await client.get(f"{URL}/chat_1", headers=ALICE)).status_code == 404
    assert (await client.delete(f"{URL}/chat_1", headers=ALICE)).status_code == 404
    assert (await client.delete(URL, headers=ALICE)).status_code == 204
    assert (await client.get(URL, headers=ALICE)).json()["total"] == 0


async def test_users_cannot_see_or_touch_each_others_conversations(client):
    await client.put(f"{URL}/shared_id", json=chat("Alice's"), headers=ALICE)
    assert (await client.get(f"{URL}/shared_id", headers=BOB)).status_code == 404
    assert (await client.get(URL, headers=BOB)).json()["total"] == 0
    assert (await client.delete(f"{URL}/shared_id", headers=BOB)).status_code == 404
    # Same id for Bob is a different conversation.
    await client.put(f"{URL}/shared_id", json=chat("Bob's"), headers=BOB)
    assert (await client.get(f"{URL}/shared_id", headers=ALICE)).json()["title"] == "Alice's"
    await client.delete(URL, headers=BOB)  # clearing Bob's chats leaves Alice's alone
    assert (await client.get(f"{URL}/shared_id", headers=ALICE)).status_code == 200
    # Admins have no read access to other people's conversations either.
    assert (await client.get(f"{URL}/shared_id", headers=ADMIN)).status_code == 404


async def test_only_admins_can_wipe_a_users_conversations(client):
    await client.put(f"{URL}/c1", json=chat(), headers=ALICE)
    assert (await client.delete(f"{URL}/by-user/alice", headers=BOB)).status_code == 403
    assert (await client.delete(f"{URL}/by-user/alice", headers=ADMIN)).status_code == 204
    assert (await client.get(URL, headers=ALICE)).json()["total"] == 0


async def test_limits_and_validation(client):
    assert (await client.put(f"{URL}/big", json=chat(n=5), headers=ALICE)).status_code == 422  # > 4 messages
    for i in range(3):
        assert (await client.put(f"{URL}/c{i}", json=chat(), headers=ALICE)).status_code == 200
    r = await client.put(f"{URL}/c9", json=chat(), headers=ALICE)
    assert r.status_code == 409 and r.json()["error"]["code"] == "LIMIT_REACHED"
    assert (await client.put(f"{URL}/c0", json=chat("Edited"), headers=ALICE)).status_code == 200  # existing ones still save
    assert (await client.put(f"{URL}/bad id!", json=chat(), headers=BOB)).status_code in (404, 422)
    r = await client.put(f"{URL}/c1", json={"title": "", "createdAt": 1, "updatedAt": 1, "messages": [{"id": "m", "role": "system", "content": "secret text"}]}, headers=BOB)
    assert r.status_code == 422 and "secret text" not in r.text


async def test_unknown_message_fields_are_not_stored(client):
    payload = chat(n=1)
    payload["messages"][0]["evil"] = "x" * 10
    payload["extra"] = "ignored"
    await client.put(f"{URL}/c1", json=payload, headers=ALICE)
    stored = client.repo.docs[("alice", "c1")]
    assert "evil" not in stored["messages"][0] and "extra" not in stored
