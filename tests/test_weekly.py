from llm_bench.weekly import changes, failures


def test_failures_lists_errored_tests_only():
    run = {"results": [
        {"test_id": "a", "raw_output": "ERROR: timeout\n", "details": {"error": "timeout"}},
        {"test_id": "b", "raw_output": "def f(): ...", "details": {"error": "AssertionError"}},
    ]}
    assert failures(run) == [{"test_id": "a", "error": "timeout"}]


def test_changes_tracks_delta_and_version():
    prev = {"runs": [{"model": "m", "total_score": 0.5, "model_version": {"digest": "x"}}]}
    cur = {"runs": [{"model": "m", "total_score": 0.75, "model_version": {"digest": "y"}},
                    {"model": "new", "total_score": 0.1}]}
    assert changes(cur, prev) == [{"model": "m", "previous_score": 0.5, "score": 0.75,
                                   "delta": 0.25, "model_version_changed": True}]
    assert changes(cur, None) == []
