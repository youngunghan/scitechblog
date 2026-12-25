---
title: "pytest Fixture Patterns: A Practical Guide"
date: 2025-12-24 15:30:00 +0900
categories: [Development, Testing]
tags: [python, pytest, fixture, testing, best-practices]
description: "Common pytest fixture patterns for clean, maintainable, and reusable test code."
image:
  path: assets/img/posts/troubleshooting/pytest_fixture_thumbnail.png
  alt: pytest Fixture Patterns
author: seoultech
mermaid: true
---

## Introduction

While refactoring a test suite with 200+ tests, I kept running into the same problems: duplicate setup code, slow tests due to repeated database connections, and tests that were impossible to read. This post documents the fixture patterns I learned to solve these issues.

## What is a Fixture?

A fixture is reusable setup/teardown code. Instead of repeating the same setup in every test, you define it once:

```python
import pytest

@pytest.fixture
def sample_user() -> dict:
    """Create a sample user for testing."""
    return {
        "id": 1,
        "name": "Test User",
        "email": "test@example.com"
    }
# end def

def test_user_has_email(sample_user: dict) -> None:
    """Test uses the fixture by adding it as a parameter."""
    assert "email" in sample_user
# end def
```

---

## Scope: Controlling Fixture Lifetime

The most confusing part of fixtures is **scope**. Here's when each scope runs:

```mermaid
flowchart LR
    subgraph S["Session"]
        DB[(Database)]
    end
    
    subgraph M["Module"]
        CLI[API Client]
    end
    
    subgraph C["Class"]
        SETUP[Class Setup]
    end
    
    subgraph F["Function"]
        DATA[Test Data]
    end
    
    DB --> CLI --> SETUP --> DATA
```

**Scope Lifecycle:**

| Scope | When Created | When Destroyed |
|-------|-------------|----------------|
| **session** | When first requested in the run | After all tests finish |
| **module** | Once per test file | After file's tests complete |
| **class** | Once per test class | After class's tests complete |
| **function** | Once per test | After each test finishes |

### Scope Comparison

| Scope | Lifetime | Created | Destroyed | Use Case |
|-------|----------|---------|-----------|----------|
| `function` | Per test | When first requested in the test | After each test | **Default.** Test data that must be fresh (e.g., mutable objects) |
| `class` | Per test class | When first requested in the class | After last test in class | Shared state within a test class |
| `module` | Per file | When first requested in the file | After last test in file | Expensive setup shared by related tests (e.g., API clients) |
| `session` | Entire run | When first requested in the run | Once at end | Very expensive setup (e.g., database, Docker containers) |

### Real-World Example: When to Use Each Scope

`Database`, `APIClient`, `Order`, `User`, `UserRepository` and `UserService` in the examples below are placeholders for your own classes.

```python
import pytest

# session: Database takes 5 seconds to start
@pytest.fixture(scope="session")
def database():
    """Start database once for entire test run."""
    db = Database()
    db.migrate()  # 5 seconds
    yield db
    db.cleanup()
# end def

# module: API client authentication takes 1 second
@pytest.fixture(scope="module")
def api_client(database):
    """Shared API client for all tests in this file."""
    client = APIClient(database)
    client.authenticate()  # 1 second
    yield client
    client.logout()
# end def

# class: Shared setup for all tests in a test class
@pytest.fixture(scope="class")
def class_data(api_client):
    """Shared data for all tests in a test class."""
    data = api_client.fetch_initial_data()
    yield data
# end def

# function (default): Test data must be fresh for each test
@pytest.fixture
def test_user(api_client):
    """Fresh user for each test (default scope)."""
    user = api_client.create_user(name="Test")
    yield user
    api_client.delete_user(user.id)  # Cleanup
# end def
```

**Result**: Instead of repeating expensive setup for every test, each scope reuses the resource appropriately. A 100-test suite can go from 600s to ~15s (illustrative figures, not a measured benchmark).

---

## Factory vs Parameterized: Which Pattern to Use?

These two patterns look similar but solve different problems:

```mermaid
flowchart LR
    subgraph Factory["Factory Pattern"]
        direction TB
        FF[create_user fixture]
        FF -->|"admin"| A[Admin User]
        FF -->|"guest"| G[Guest User]
        FF -->|"any name"| N[Custom User]
    end
    
    subgraph Parameterized["Parameterized Fixture"]
        direction TB
        PF[user fixture with params]
        PF -->|Run 1| U1[User Type A]
        PF -->|Run 2| U2[User Type B]
        PF -->|Run 3| U3[User Type C]
    end
```

### Pattern Comparison

| Aspect | Factory | Parameterized |
|--------|---------|---------------|
| **Test runs** | Once | N times (once per param) |
| **Control** | Test decides what to create | Fixture decides all variations |
| **Use case** | Need different objects in same test | Test same logic with different inputs |
| **Output** | Function that creates objects | Each param value becomes a test |

### Factory Pattern: Multiple Objects in One Test

When you need **different objects within the same test**:

```python
import pytest

@pytest.fixture
def create_order():
    """Factory: create orders with custom attributes."""
    orders = []
    
    def _create(product: str, quantity: int = 1) -> Order:
        order = Order(product=product, quantity=quantity)
        orders.append(order)
        return order
    # end def
    
    yield _create
    
    for order in orders:
        order.delete()
    # end for
# end def

def test_order_total(create_order) -> None:
    """Test needs multiple different orders."""
    laptop = create_order("Laptop", quantity=2)
    mouse = create_order("Mouse", quantity=5)
    
    assert laptop.total > mouse.total
# end def
```

### Parameterized Fixture: Same Test, Multiple Inputs

When you need to **run the same test with different inputs**:

```python
import pytest

@pytest.fixture(params=[
    {"role": "admin", "can_delete": True},
    {"role": "editor", "can_delete": False},
    {"role": "viewer", "can_delete": False},
], ids=["admin", "editor", "viewer"])
def user_permissions(request):
    """Each param becomes a separate test run."""
    return request.param
# end def

def test_delete_permission(user_permissions) -> None:
    """This test runs 3 times (once per role)."""
    role = user_permissions["role"]
    expected = user_permissions["can_delete"]
    
    user = User(role=role)
    assert user.can_delete() == expected
# end def
```

**Test output shows 3 tests:**
```text
test_delete_permission[admin] PASSED
test_delete_permission[editor] PASSED
test_delete_permission[viewer] PASSED
```

---

## Fixture Composition: Building Complex Setups

Chain fixtures to build complex objects from simple parts:

```mermaid
flowchart LR
    DB[(database)] --> R[repository]
    R --> S[service]
    S --> C[controller]
    
    subgraph "Test uses controller"
        T[test_api]
    end
    
    C --> T
```

```python
import pytest

@pytest.fixture
def database():
    return Database()
# end def

@pytest.fixture
def repository(database):
    """Depends on database fixture."""
    return UserRepository(database)
# end def

@pytest.fixture
def service(repository):
    """Depends on repository fixture."""
    return UserService(repository)
# end def

def test_user_creation(service) -> None:
    """Test only requests 'service', but automatically gets database + repository."""
    user = service.create_user("Alice")
    assert user.name == "Alice"
# end def
```

---

## Autouse: When to Use (and When Not To)

`autouse=True` makes a fixture run for every test without explicitly requesting it.

| Use Case | Autouse? | Why |
|----------|----------|-----|
| Reset environment variables | Yes | Every test needs clean environment |
| Database transaction rollback | Yes | Every test needs isolation |
| Mock external API | **No** | Only some tests need mocking |
| Create test user | **No** | Not every test needs a user |

```python
import pytest

@pytest.fixture(autouse=True)
def reset_environment(monkeypatch):
    """Set TEST_MODE for each test, then restore its previous value."""
    monkeypatch.setenv("TEST_MODE", "true")
# end def
```

Using pytest's `monkeypatch` fixture matters here: its teardown restores the previous value if `TEST_MODE` was already set, and removes the variable only if it was originally absent. An unconditional `os.environ.pop(...)` would accidentally erase a value supplied by the developer or CI runner.

---

## conftest.py: Sharing Fixtures

Fixtures in `conftest.py` are automatically available to all tests in that directory and subdirectories:

```text
tests/
├── conftest.py          # Available to ALL tests
├── unit/
│   ├── conftest.py      # Available to unit/ tests only
│   └── test_user.py
└── integration/
    ├── conftest.py      # Available to integration/ tests only
    └── test_api.py
```

---

## Pattern Decision Flowchart

```mermaid
flowchart TD
    Q1{Need same data for multiple tests?}
    Q1 -->|No| INLINE[Just use inline setup]
    Q1 -->|Yes| Q2{Need multiple objects in one test?}
    
    Q2 -->|Yes| FACTORY[Use Factory Pattern]
    Q2 -->|No| Q3{Need to test same logic with different inputs?}
    
    Q3 -->|Yes| PARAM[Use Parameterized Fixture]
    Q3 -->|No| Q4{Should run for every test automatically?}
    
    Q4 -->|Yes| AUTOUSE[Use autouse=True]
    Q4 -->|No| BASIC[Use Basic Fixture]
```

---

## Quick Reference

| Pattern | When to Use | Example |
|---------|-------------|---------|
| **Basic** | Simple reusable setup | `sample_user` fixture |
| **Scope** | Control when fixture is created/destroyed | `session` for DB, `function` for test data |
| **Factory** | Need multiple different objects in one test | `create_order("Laptop")`, `create_order("Mouse")` |
| **Parameterized** | Run same test with different inputs | Test 3 user roles with same logic |
| **Composition** | Build complex objects from simple parts | `service` depends on `repository` depends on `database` |
| **Autouse** | Must run for every test | Environment reset, transaction rollback |

---

## Conclusion

**Key Takeaways:**

1. Pick the scope by how long the resource should live: `function`, the default, for data that must be fresh, and `session` for very expensive setup such as a database.
2. Use a factory when one test needs several different objects, and a parameterized fixture when the same test must run with several inputs.
3. Fixtures can depend on other fixtures, so a test requests only the one it uses.
4. Keep `autouse=True` for what every test needs, and change environment variables through `monkeypatch`, which restores them.
5. Put shared fixtures in `conftest.py`; its directory and the subdirectories can use them.

## Resources

- **pytest**: [fixture how-to](https://docs.pytest.org/en/stable/how-to/fixtures.html) (scopes, autouse, factories, parametrization), [fixtures reference](https://docs.pytest.org/en/stable/reference/fixtures.html) (`conftest.py`), [monkeypatch how-to](https://docs.pytest.org/en/stable/how-to/monkeypatch.html)
