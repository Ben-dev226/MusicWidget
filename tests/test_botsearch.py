from core.app import MusicWidgetApp
from telegram.botsearch import describe
from tests.fakes import FakeClient


def make_app(qapp, data):
    app = MusicWidgetApp(client_factory=FakeClient)
    app.db.set("bot_username", "@mon_bot")
    app.session.state = "ready"
    app.session.client = FakeClient()
    app.db.set("channel_id", 77)
    return app


def reply(client, kind, answer):
    request, callback = next((r, c) for r, c in reversed(client.requests)
                             if r["@type"] == kind)
    callback(answer)
    return request


def test_search_then_add(qapp, data):
    app = make_app(qapp, data)
    bot, client = app.botsearch, app.session.client
    got, added, errors = [], [], []
    bot.results.connect(got.append)
    bot.added.connect(added.append)
    bot.error.connect(errors.append)
    bot.search("tragician")
    request = reply(client, "searchPublicChat",
                    {"@type": "chat", "type": {"@type": "chatTypePrivate", "user_id": 5}})
    assert request["username"] == "mon_bot"
    request = reply(client, "getInlineQueryResults", {
        "@type": "inlineQueryResults", "inline_query_id": "123", "results": [
            {"@type": "inlineQueryResultAudio", "id": "a1",
             "audio": {"title": ".tragician.", "performer": "Frank Iero"}},
            {"@type": "inlineQueryResultArticle", "id": "x", "title": "Pub"},
            {"@type": "inlineQueryResultPhoto", "id": "p"}]})
    assert (request["bot_user_id"], request["chat_id"]) == (5, 77)
    assert [r["id"] for r in got[0]] == ["a1", "x"] and got[0][0]["subtitle"] == "Frank Iero"
    bot.add(got[0][0])
    request = reply(client, "sendInlineQueryResultMessage", {"@type": "message"})
    assert (request["query_id"], request["result_id"], request["chat_id"]) == (123, "a1", 77)
    assert added == [".tragician."] and not errors
    bot.search("autre")          # le bot déjà résolu n'est pas redemandé
    assert [r["@type"] for r, _ in client.requests].count("searchPublicChat") == 1
    app.shutdown()


def test_errors_are_reported(qapp, data):
    app = make_app(qapp, data)
    bot, client = app.botsearch, app.session.client
    errors = []
    bot.error.connect(errors.append)
    bot.search("x")
    reply(client, "searchPublicChat", {"@type": "error", "message": "USERNAME_NOT_OCCUPIED"})
    assert "introuvable" in errors[-1]
    app.db.set("bot_username", "")
    bot.search("x")
    assert "Aucun bot" in errors[-1]
    app.db.set("channel_id", None)
    app.db.set("bot_username", "a")
    bot.search("x")
    assert "canal" in errors[-1]
    app.shutdown()


def test_describe_ignores_unknown_kinds():
    assert describe({"@type": "inlineQueryResultPhoto", "id": "1"}) is None
