### Task 4: SIGAA Student Creation

**Files:**
- Modify: `apps/api/app/main.py`
- Modify: `apps/api/app/services/sigaa_login_service.py`
- Modify: `apps/api/app/schemas.py`
- Create or modify: `apps/api/test_student_login_persistence.py`

**Interfaces:**
- Consumes: `learning_store.upsert_student`
- Produces: Login response includes optional `profile_id: str | None`

- [ ] **Step 1: Write failing login persistence test**

Create `apps/api/test_student_login_persistence.py`:

```python
import subprocess

from app.schemas import SigaaLoginRequest
from app.services import learning_store
from app.services import sigaa_login_service


def test_sigaa_login_creates_student_with_stable_profile_id(monkeypatch, tmp_path):
    learning_store.init_learning_store(tmp_path / "learning.sqlite3")

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="USER_NAME:Alice\nUSER_ROLE:student\nCOURSES:CALCULO I\n",
            stderr="",
        )

    monkeypatch.setattr(sigaa_login_service, "DATA_DIR", tmp_path)
    monkeypatch.setattr(sigaa_login_service, "_resolve_node_binary", lambda: "node")
    monkeypatch.setattr(sigaa_login_service.subprocess, "run", fake_run)
    monkeypatch.setattr(sigaa_login_service, "invalidate_user", lambda user_id: None)

    body = SigaaLoginRequest(
        user_id="alice",
        username="alice.sigaa",
        password="secret",
        url="https://sigaa.ufpb.br",
        institution="UFPB",
    )

    first = sigaa_login_service.run_sigaa_login(body, mode="login")
    second = sigaa_login_service.run_sigaa_login(body, mode="login")
    student = learning_store.get_student("alice")

    assert first["profile_id"] == second["profile_id"]
    assert student["student_id"] == "alice"
    assert student["sigaa_user_id"] == "alice.sigaa"
    assert student["name"] == "Alice"
```

- [ ] **Step 2: Run test and verify RED**

Run: `python -m pytest apps/api/test_student_login_persistence.py -q`

Expected: FAIL because `profile_id` is not produced.

- [ ] **Step 3: Integrate student upsert**

In `sigaa_login_service.run_sigaa_login()`, after final enrolled courses are resolved, call:

```python
student = learning_store.upsert_student(
    student_id=body.user_id,
    sigaa_user_id=username,
    name=user_name,
    role=role,
    subjects=courses,
)
```

Return `profile_id=student["profile_id"]`.

In `LoginResponse`, add `profile_id: str | None = None`.

In `main.startup()`, call `learning_store.init_learning_store()`.

In `sigaa_login()`, pass `profile_id=result.get("profile_id")` into `LoginResponse`.

- [ ] **Step 4: Run focused login tests**

Run:

```bash
python -m pytest apps/api/test_student_login_persistence.py -q
```

Expected: PASS.

Run:

```bash
python -m pytest apps/api/test_sigaa_sync_service.py::test_sigaa_login_passes_password_only_in_environment -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/main.py apps/api/app/services/sigaa_login_service.py apps/api/app/schemas.py apps/api/test_student_login_persistence.py
git commit -m "feat: create students on sigaa login"
```


