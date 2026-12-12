from pipeline import dedup
from pipeline.normalize import comparison_key

BASE = ("भारत एक विशाल देश है जिसकी संस्कृति बहुत पुरानी है और यहाँ अनेक भाषाएँ बोली जाती हैं "
        "हर राज्य की अपनी परंपराएँ त्योहार भोजन और पहनावा है जो इसे दुनिया में अनोखा बनाते हैं")


def test_exact_and_near_duplicates_point_to_first_doc():
    state = dedup.new_state()
    assert dedup.check_duplicate(state, "a", comparison_key(BASE)) == (None, None)
    # same text after normalization (punctuation, case) -> exact duplicate
    assert dedup.check_duplicate(state, "b", comparison_key(BASE + "।")) == ("exact_dup", "a")
    # one word changed at the very end -> near duplicate
    near = BASE.rsplit(" ", 1)[0] + " बनाता"
    assert dedup.check_duplicate(state, "c", comparison_key(near)) == ("near_dup", "a")
    # different text -> kept
    other = "आज मौसम बहुत सुहावना है और हम सब पार्क में घूमने जा रहे हैं शाम को घर लौटेंगे"
    assert dedup.check_duplicate(state, "d", comparison_key(other)) == (None, None)
