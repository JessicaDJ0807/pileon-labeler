"""Live code path with a mock client (real atproto models) and a fake NLI pipeline."""

from types import SimpleNamespace

from atproto import models

unspecced_defs = models.AppBskyUnspeccedDefs
get_post_thread_v2 = models.AppBskyUnspeccedGetPostThreadV2
get_post_thread_other_v2 = models.AppBskyUnspeccedGetPostThreadOtherV2

from pileon.bsky_api import BlueskyGateway
from pileon.directedness import DirectednessClassifier
from pileon.signals import compute_behavior_signals

TARGET = "did:plc:target"
ROOT_URI = f"at://{TARGET}/app.bsky.feed.post/root"
WHEN = "2026-11-03T07:44:38.988Z"


def post_view(did, handle, rkey, text, parent_uri=None, reply_count=0, quote_count=0):
    reply = None
    if parent_uri:
        ref = models.ComAtprotoRepoStrongRef.Main(uri=parent_uri, cid="bafyparent")
        reply = models.AppBskyFeedPost.ReplyRef(parent=ref, root=ref)
    return models.AppBskyFeedDefs.PostView(
        uri=f"at://{did}/app.bsky.feed.post/{rkey}", cid="bafy" + rkey,
        author=models.AppBskyActorDefs.ProfileViewBasic(did=did, handle=handle),
        record=models.AppBskyFeedPost.Record(text=text, created_at=WHEN, reply=reply),
        indexed_at=WHEN, reply_count=reply_count, quote_count=quote_count)


def thread_item(depth, pv):
    value = unspecced_defs.ThreadItemPost(post=pv, hidden_by_threadgate=False, more_parents=False,
                                          more_replies=0, muted_by_viewer=False, op_thread=False)
    return get_post_thread_v2.ThreadItem(depth=depth, uri=pv.uri, value=value)


def mock_client():
    root = post_view(TARGET, "target.test", "root", "my post", reply_count=12, quote_count=1)
    replies = [post_view(f"did:plc:s{i}", f"s{i}.test", f"r{i}", "you are a clown", ROOT_URI) for i in range(10)]
    hidden = [post_view("did:plc:h1", "h1.test", "rh", "you are trash", ROOT_URI)]
    quote = post_view("did:plc:q1", "q1.test", "q", "look at this lol")
    friend = "did:plc:s0"

    def relationships(params):
        rels = [models.AppBskyGraphDefs.Relationship(
            did=d, followed_by=("at://x/app.bsky.graph.follow/1" if d == friend else None))
            for d in params["others"]]
        return models.AppBskyGraphGetRelationships.Response(relationships=rels)

    def profiles(params):
        return models.AppBskyActorGetProfiles.Response(profiles=[
            models.AppBskyActorDefs.ProfileViewDetailed(did=d, handle=d.split(":")[-1] + ".test",
                                                        followers_count=100) for d in params["actors"]])

    feed = models.AppBskyFeedGetAuthorFeed.Response(feed=[
        models.AppBskyFeedDefs.FeedViewPost(post=post_view(TARGET, "target.test", f"old{i}", "old", reply_count=1))
        for i in range(5)])

    return SimpleNamespace(
        resolve_handle=lambda handle: SimpleNamespace(did=TARGET),
        app=SimpleNamespace(bsky=SimpleNamespace(
            feed=SimpleNamespace(
                get_posts=lambda p: models.AppBskyFeedGetPosts.Response(posts=[root]),
                get_quotes=lambda p: models.AppBskyFeedGetQuotes.Response(posts=[quote], uri=ROOT_URI),
                get_author_feed=lambda p: feed,
                get_post_thread=lambda p: None),
            unspecced=SimpleNamespace(
                get_post_thread_v2=lambda p: get_post_thread_v2.Response(
                    thread=[thread_item(0, root)] + [thread_item(1, r) for r in replies], has_other_replies=True),
                get_post_thread_other_v2=lambda p: get_post_thread_other_v2.Response(
                    thread=[get_post_thread_other_v2.ThreadItem(depth=1, uri=h.uri, value=thread_item(1, h).value)
                            for h in hidden])),
            actor=SimpleNamespace(get_profiles=profiles),
            graph=SimpleNamespace(get_relationships=relationships))))


def test_live_gateway_normalises_real_sdk_objects(tmp_path):
    gateway = BlueskyGateway(mock_client(), tmp_path, mode="auto")
    assert gateway.url_to_uri("https://bsky.app/profile/target.test/post/root") == ROOT_URI
    bundle = gateway.get_bundle(ROOT_URI)
    kinds = [i["kind"] for i in bundle["interactions"]]
    assert kinds.count("reply") == 11 and kinds.count("quote") == 1
    assert sum(i["hidden"] for i in bundle["interactions"]) == 1
    assert bundle["relationships"]["did:plc:s0"]["follows_target"] is True
    assert bundle["baseline_replies"] == 1
    signals = compute_behavior_signals(bundle)
    assert signals.n_strangers == 11 and signals.n_hidden == 1
    assert gateway.stats.api_calls > 0

    # second gateway in replay mode reads what the first one recorded
    replay = BlueskyGateway(None, tmp_path, mode="replay")
    assert replay.get_bundle(ROOT_URI)["interactions"] == bundle["interactions"]
    assert replay.stats.api_calls == 0


def test_nli_scoring_path_with_stub_pipeline():
    classifier = DirectednessClassifier(use_nli=False)

    def stub_pipe(inputs, candidate_labels, **kwargs):
        def scores(text):
            attack = 0.9 if "clown" in text else 0.1
            critique = 0.8 if "evidence" in text else 0.1
            return [attack, critique, 0.05, 0.05]
        return [{"labels": candidate_labels, "scores": scores(t.split("Response:")[-1])} for t in inputs]

    classifier.pipe = stub_pipe
    context = {"author": "target.test", "text": "my post", "quoted_author": None, "quoted_text": "",
               "alt": "", "has_embed": False}
    labels = classifier.classify(context, ["what a clown", "the evidence says otherwise", "lol"],
                                 ["quote", "quote", "reply"])
    assert labels == ["poster", "critique", "mockery"]
    assert classifier.backend.startswith("nli:")
