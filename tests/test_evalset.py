from pipeline import evalset


def test_cross_script_skeleton_matches_hinglish():
    dev = evalset.devanagari_to_skeleton_words("मुझे नहीं करना है")
    lat = evalset.latin_skeleton_words("mujhe nahi karna hai")
    assert dev == lat == ["mjh", "nh", "krn", "h"]


def test_cross_script_leak_is_found():
    eval_doc = {"id": "e1", "lang": "hi", "text": "आज मुझे बाजार नहीं जाना है क्योंकि बहुत बारिश हो रही है"}
    index = evalset.build_eval_index([eval_doc])
    train = {"id": "t1", "lang": "hi-Latn", "text": "aaj mujhe bazaar nahi jaana hai kyonki bahut baarish ho rahi hai"}
    matches, _ = evalset.check_train_doc(index, train)
    assert [(m[0], m[1], m[2]) for m in matches] == [("e1", "t1", "cross_script")]


def test_eval_picker_keeps_lowest_hash_per_language():
    picker = evalset.new_picker()
    for i in range(1000):
        evalset.offer(picker, {"id": f"doc{i}", "lang": "hi", "text": "x"})
    picked = evalset.picked_docs(picker, {"hi": 1000})
    assert len(picked) == 100                        # capped at EVAL_MAX_SHARE = 10%
    assert picked == evalset.picked_docs(picker, {"hi": 1000})   # deterministic
    assert len(evalset.picked_docs(picker, {"hi": 100000})) == 170
