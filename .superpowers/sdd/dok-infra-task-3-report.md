# Task 3 Report: Link Chat Metrics to Persisted Interactions

## Implementation

- Captured the record returned by `save_student_interaction()` in the chat route.
- Forwarded its `interaction_id` through `_save_metrics()` to `save_pipeline_metrics()` for successful chat responses.
- Kept `interaction_id` as `None` for Groq errors, RAG retrieval errors, and persistence failures that occur before the interaction is saved.
- Preserved existing API response and HTTP status behavior.

## Tests

- Added an assertion that successful `pipeline_metrics.interaction_id` matches the persisted student interaction.
- Added an assertion that a pre-interaction RAG retrieval failure stores a null `interaction_id`.
- RED: `python -m pytest apps/api/test_chat_learning_pipeline.py -q` failed as expected because the successful metrics row had a null interaction ID.
- GREEN: `python -m pytest apps/api/test_chat_learning_pipeline.py apps/api/test_learning_store.py -q` passed: 14 tests.

## Commit Scope

Only `apps/api/app/routes/chat.py` and `apps/api/test_chat_learning_pipeline.py` are staged for the Task 3 commit.

## Minor Coverage Follow-up

- Added assertions that Groq-error and pre-interaction persistence-failure metrics rows keep a null `interaction_id`.
- Verified with `python -m pytest apps/api/test_chat_learning_pipeline.py apps/api/test_learning_store.py -q`: 14 tests passed.
