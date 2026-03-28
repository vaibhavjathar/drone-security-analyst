# Testing Documentation

## Why We Test (And What It Means)

Testing isn't about perfection—it's about catching the things that will definitely break in production. For a security system, that means:

- Off-by-one errors that make the sliding window explode
- Alert rules that fire when they shouldn't (false positives waste security teams' time)
- Rules that *don't* fire when they should (missed threats)
- Database writes that silently fail
- Search queries that return garbage results

Each test is laser-focused on one component's core responsibility. Simulator tests validate that we have the right data. Alert tests validate that we catch threats correctly. Logger tests validate that data actually persists. This makes debugging fast: if a test fails, you know exactly which component broke.

We built 19 unit tests that all pass in about 24 seconds. That's fast enough to run before every commit.

---

## Running the Tests

**Run everything:**
```bash
pytest tests/ -v
```

**Run one test class:**
```bash
pytest tests/test_agent.py::TestAlertEngine -v
```

**Run one specific test:**
```bash
pytest tests/test_agent.py::TestAlertEngine::test_midnight_loitering_triggers_alert -v
```

**Run with extra details:**
```bash
pytest tests/ -vv
```

**Stop at first failure:**
```bash
pytest tests/ -x
```

---

## The 19 Tests (What They Actually Verify)

### Simulator Tests (4 tests)
**Why test the simulator?** It generates the ground truth. Garbage in = garbage out. If the simulator is broken, the whole pipeline is ruined.

**Test 1: `test_generates_20_events`**
- **What we're checking:** Does it actually create exactly 20 frames?
- **The setup:** Call `simulator.generate_session()`
- **What we expect:** Get back a list of 20 events
- **Why it matters:** The spec literally says "20 frames". If we get 15 or 25, everything downstream is wrong.
- **Status:** ✅ PASSES

**Test 2: `test_event_has_required_fields`**
- **What we're checking:** Does each event have all the fields we need?
- **The setup:** Generate events and pick the first one
- **What we expect:** It has keys for `frame_id`, `timestamp`, `location`, `description`
- **Why it matters:** If any field is missing, later components will crash trying to access it.
- **Status:** ✅ PASSES

**Test 3: `test_blue_ford_event_exists`**
- **What we're checking:** Is there a specific Blue Ford event we're supposed to log?
- **The setup:** Generate all 20 events and search for the Blue Ford
- **What we expect:** Frame 6, at 12:00, at the garage, description mentions "Blue Ford F150"
- **Why it matters:** This is an explicit spec requirement. The system must demonstrate logging vehicle details correctly.
- **Status:** ✅ PASSES

**Test 4: `test_loitering_event_exists`**
- **What we're checking:** Is there a loitering event that should trigger our main alert?
- **The setup:** Generate all 20 events and search for loitering
- **What we expect:** Frame 14, at 00:01, at main gate, description mentions loitering/person
- **Why it matters:** This is the primary alert trigger. Must exist for demos and must be correct.
- **Status:** ✅ PASSES

---

### Context Manager Tests (4 tests)
**Why test the context manager?** It's the system's memory. If this breaks, the agent loses situational awareness. Pattern detection becomes impossible.

**Test 5: `test_sliding_window_max_size`**
- **What we're checking:** Does the sliding window actually enforce its size limit?
- **The setup:** Create a context manager with window_size=10, add 15 frames
- **What we expect:** Only the last 10 frames remain in memory
- **Why it matters:** If the window grows unbounded, memory usage explodes. On a real drone fleet, this would crash the system.
- **Status:** ✅ PASSES

**Test 6: `test_all_events_kept_in_session`**
- **What we're checking:** Even though the sliding window only shows 10 frames, are we still counting all objects from the full session?
- **The setup:** Add 15 frames with repeated objects, check the frequency counter
- **What we expect:** Object counts include all 15 frames, not just the last 10
- **Why it matters:** The agent needs to know "this person appeared 3 times across the session" even if the current window doesn't show all 3. Otherwise, it can't spot patterns.
- **Status:** ✅ PASSES

**Test 7: `test_object_count_tracks_repeats`**
- **What we're checking:** If the same object appears multiple times, is it counted correctly?
- **The setup:** Add 3 frames with "Security Guard" in each
- **What we expect:** Object counter shows Security Guard = 3
- **Why it matters:** Repeat detection is crucial for pattern matching. "The same vehicle again?" is a strong signal for suspicious behavior.
- **Status:** ✅ PASSES

**Test 8: `test_context_summary_not_empty`**
- **What we're checking:** Does the context manager generate useful summaries?
- **The setup:** Add 5 varied frames, generate a context summary
- **What we expect:** Get back a non-empty string describing recent activity
- **Why it matters:** If the summary is empty, the agent has no context. It's like asking a detective to solve a case with a blank notebook.
- **Status:** ✅ PASSES

---

### Alert Engine Tests (5 tests)
**Why test the alert engine this thoroughly?** It's the safety net. If alert rules don't fire correctly, you miss real threats *or* spam the security team with false alarms. Both are bad.

**Test 9: `test_midnight_loitering_triggers_alert`**
- **What we're checking:** Does our main alert rule work?
- **The setup:** Create a frame with a person loitering at 00:01 (1 AM)
- **What we expect:** Alert fires with severity="critical"
- **Why it matters:** Loitering at midnight is the #1 threat pattern. This must not miss. Ever.
- **Status:** ✅ PASSES

**Test 10: `test_no_alert_daytime_walking`**
- **What we're checking:** Don't we fire false alarms on normal daytime activity?
- **The setup:** Same loitering activity but at 14:00 (2 PM)
- **What we expect:** No alert fires
- **Why it matters:** A security guard walking around at 2 PM is 100% normal. If we alert on this, we've trained the security team to ignore alerts (the worst possible outcome).
- **Status:** ✅ PASSES

**Test 11: `test_unknown_vehicle_at_night_triggers_warning`**
- **What we're checking:** Do we catch suspicious vehicles at night?
- **The setup:** Unknown vehicle at 02:00 without lights
- **What we expect:** Alert fires with severity="warning"
- **Why it matters:** Weird car at 2 AM is definitely worth flagging.
- **Status:** ✅ PASSES

**Test 12: `test_tampering_triggers_alert_anytime`**
- **What we're checking:** Do we catch tampering regardless of time?
- **The setup:** Fence tampering at 10:00 (daytime)
- **What we expect:** Alert fires with severity="critical"
- **Why it matters:** Tampering is a threat anytime, not just at night. Our rules must catch this regardless of timestamp.
- **Status:** ✅ PASSES

**Test 13: `test_delivery_daytime_no_alert`**
- **What we're checking:** Do normal expected events NOT trigger false alarms?
- **The setup:** A known delivery van (Amazon) at the main gate in morning
- **What we expect:** No alert fires
- **Why it matters:** Deliveries are routine. If we alert on them, we're generating noise that masks real threats.
- **Status:** ✅ PASSES

---

### Event Logger Tests (3 tests)
**Why test the logger?** The logger is the source of truth for post-session analysis. If it doesn't persist data correctly, the audit trail is lost. That's a serious problem for security and compliance.

**Test 14: `test_truck_logged_correctly`**
- **What we're checking:** Can we save and retrieve vehicle events?
- **The setup:** Log an event about Blue Ford F150 at the garage
- **What we expect:** Event appears in the database; query by object "Blue Ford F150" returns it
- **Why it matters:** The spec explicitly requires logging vehicle details. This must work end-to-end.
- **Status:** ✅ PASSES

**Test 15: `test_alert_logged_separately`**
- **What we're checking:** Do alerts get tracked in their own table?
- **The setup:** Log a regular event and an alert
- **What we expect:** Can query them separately; alert count is accurate
- **Why it matters:** Reporting later requires counting "how many alerts?" separately from "how many events?". If they're mixed together, reporting breaks.
- **Status:** ✅ PASSES

**Test 16: `test_query_by_object`**
- **What we're checking:** Can we find events by the objects in them?
- **The setup:** Log multiple events with different objects (Truck, Car, Truck)
- **What we expect:** Query for "Truck" returns exactly 2 rows
- **Why it matters:** Post-session investigation often starts with "show me all truck activity". This is a core feature.
- **Status:** ✅ PASSES

---

### Frame Indexer Tests (3 tests)
**Why test the indexer?** Semantic search is the coolest feature. It's also the most fragile. If embeddings break or ChromaDB fails to persist, the search experience breaks completely.

**Test 17: `test_indexes_and_counts`**
- **What we're checking:** Can we index frames and count them?
- **The setup:** Index 5 frames into ChromaDB
- **What we expect:** `indexer.count()` returns 5
- **Why it matters:** If frames don't get indexed, they're invisible to search. This is a silent failure that's hard to spot.
- **Status:** ✅ PASSES

**Test 18: `test_query_returns_relevant_result`**
- **What we're checking:** Does semantic search actually work?
- **The setup:** Index a frame about a truck, then query "truck events"
- **What we expect:** The truck frame appears in the results
- **Why it matters:** If semantic search returns random garbage, the feature is useless. Confirming that "truck" semantically matches the truck frame in our domain (security language) is essential.
- **Status:** ✅ PASSES

**Test 19: `test_upsert_does_not_duplicate`**
- **What we're checking:** Does "upsert" (update if exists) actually prevent duplicates?
- **The setup:** Index the same frame twice
- **What we expect:** `indexer.count()` still returns 1, not 2
- **Why it matters:** Upsert is supposed to update, not append. If it duplicates, we'll see the same frame multiple times in search results.
- **Status:** ✅ PASSES

---

## Full Test Output

Here's what passes:
```
============================= test session starts ==============================
tests/test_agent.py::TestSimulator::test_generates_20_events PASSED      [  5%]
tests/test_agent.py::TestSimulator::test_event_has_required_fields PASSED [ 10%]
tests/test_agent.py::TestSimulator::test_blue_ford_event_exists PASSED   [ 15%]
tests/test_agent.py::TestSimulator::test_loitering_event_exists PASSED   [ 21%]
tests/test_agent.py::TestContextManager::test_sliding_window_max_size PASSED [ 26%]
tests/test_agent.py::TestContextManager::test_all_events_kept_in_session PASSED [ 31%]
tests/test_agent.py::TestContextManager::test_object_count_tracks_repeats PASSED [ 36%]
tests/test_agent.py::TestContextManager::test_context_summary_not_empty PASSED [ 42%]
tests/test_agent.py::TestAlertEngine::test_midnight_loitering_triggers_alert PASSED [ 47%]
tests/test_agent.py::TestAlertEngine::test_no_alert_daytime_walking PASSED [ 52%]
tests/test_agent.py::TestAlertEngine::test_unknown_vehicle_at_night_triggers_warning PASSED [ 57%]
tests/test_agent.py::TestAlertEngine::test_tampering_triggers_alert_anytime PASSED [ 63%]
tests/test_agent.py::TestAlertEngine::test_delivery_daytime_no_alert PASSED [ 68%]
tests/test_agent.py::TestEventLogger::test_truck_logged_correctly PASSED [ 73%]
tests/test_agent.py::TestEventLogger::test_alert_logged_separately PASSED [ 78%]
tests/test_agent.py::TestEventLogger::test_query_by_object PASSED        [ 84%]
tests/test_agent.py::TestFrameIndexer::test_indexes_and_counts PASSED    [ 89%]
tests/test_agent.py::TestFrameIndexer::test_query_returns_relevant_result PASSED [ 94%]
tests/test_agent.py::TestFrameIndexer::test_upsert_does_not_duplicate PASSED [100%]

======================== 19 passed in 24.15s =======================
```

**All green.** ~24 seconds. Done.

---

## Minor Warnings (They're Fine)

You might see some deprecation warnings about `datetime.utcnow()` being deprecated in favor of timezone-aware datetimes. These are Python's way of saying "hey, you might want to update this eventually." They don't affect functionality. All 19 tests still pass. Scheduled for future Python versions.

---

## What We Intentionally Did NOT Test

**The full pipeline (main.py start-to-finish)**
- This is tested manually when we run `python3 main.py`
- Testing would be slow and fragile (depends on Groq API availability)
- Better to trust the unit tests and manual validation

**The Streamlit app**
- UI testing is expensive and breaks easily
- Instead, we tested the underlying functions that the app uses (logger, indexer)
- If the functions work, the app will work

**LLM prompts**
- Can't test deterministically (LLM outputs vary)
- Instead, we test the pipeline *behavior* (is the output sensible? does it trigger alerts correctly?)
- Functional testing is more robust than prompt testing

**ChromaDB version compatibility**
- Assume chromadb>=0.5.0
- If there's a version issue, we catch it quickly in dev
- Not worth test coverage

These would add significant complexity with diminishing returns. The 19 tests we have catch the critical failure modes.

---

## Testing Lessons We Learned

### Database Persistence is Tricky
Testing ChromaDB and SQLite requires careful setup/teardown. Each test gets a fresh temporary database so tests don't interfere with each other. In production, we use persistent databases. In tests, we use ephemeral/in-memory databases.

### Alert Rules Need Edge Case Thinking
The hardest part was getting alert thresholds right:
- Night is 22:00 to 05:59, but what about 23:59 vs 00:00? (off-by-one is a classic bug)
- False positives (delivery vans) vs. true positives (unknown vehicles) need careful balance
- Every edge case needs a test

### Semantic Search Requires Domain Validation
We had to verify that "truck" semantically matched truck-related frames, not random noise. Sentence transformers generally work well, but confirming it works for *this specific domain* (security event language) took manual tuning.

### Test Independence Matters
If tests depend on each other or share state, when one fails, it cascades. We built each test to be completely independent. Can run them in any order. Very valuable for debugging.

---

## Common Test Failures (And How to Fix Them)

**"ModuleNotFoundError: No module named 'test_agent'"**
→ You're not in the right directory. Run `pytest` from the project root.

**"Tests hang forever"**
→ Increase timeout: `pytest tests/ -v --timeout=60`

**"ChromaDB Rust Panic"**
→ Delete `chroma_db/` folder and `security_events.db` file
→ Tests will recreate them fresh

**"Test passes alone but fails with others"**
→ There's state bleeding between tests
→ Check cleanup code in conftest or test teardown

---

## Test Design Philosophy

**Test the behavior, not the implementation.** Don't test "does it call function X?" Test "does the right thing happen?" This makes tests robust to refactoring.

**One assertion per test (when possible).** If a test checks 10 things and one fails, you have to debug 10 things. Better to have 10 focused tests.

**Test the happy path AND the sad path.** Test that alerts fire when they should (happy) AND don't fire when they shouldn't (sad).

**Name tests like sentences.** `test_midnight_loitering_triggers_alert` tells you exactly what's being tested. Better than `test_alert_engine`.

---

## Future Testing Ideas

If this grows:
- **Integration tests** → Run the full pipeline end-to-end, mock Groq API
- **Performance tests** → How fast can we process 1000 frames?
- **Fuzz testing** → Send garbage data, verify graceful failure
- **LLM output testing** → Mock Groq responses, test parsing
- **Concurrent access tests** → Multiple drones hitting the logger at once

For now, the 19 tests are sufficient and fast.

---

## Running Tests in CI/CD

If you want tests to run automatically on every commit:

**GitHub Actions example:**
```yaml
name: Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      - uses: actions/setup-python@v2
        with:
          python-version: 3.9
      - run: pip install -r requirements.txt
      - run: pytest tests/ -v --timeout=60
```

This runs all tests automatically on every push. If any test fails, the build fails.

---

## Summary

**19 tests. 24 seconds. All pass.**

The test suite validates that:
✅ Simulator generates correct data
✅ Context manager tracks patterns
✅ Alert engine fires correctly and not on false positives
✅ Logger persists to database
✅ Indexer enables semantic search

Every component has a clear contract. Tests verify that contract. When a test fails, you know exactly what broke.

That's good testing.
