# Architecture

How the code is organised today, and the rules that keep it that way. The [README](../README.md) shows the finished application we are building towards.

## The flow of one question

```
cli.py  ->  settings.py    read and check the settings
        ->  documents.py   split the handbook into pieces
        ->  assistant.py   search.py -> prompt.py -> model.py
        ->  the answer, with its sources
```

## Folders

| Folder | Contents |
|---|---|
| `src/handbook_assistant/` | The application. Nothing else is needed to run it, apart from documents and settings |
| `tests/` | Automatic tests, with their own small handbook and questions |
| `data/handbook/` | The company documents |
| `data/evaluation/` | Questions with known answers, and the saved search score |
| `lessons/` | One guide and video per lesson. The application never uses this folder |
| `tools/` | Scripts that make the lesson videos |
| `docs/` | Documents about the whole project |

## Modules

| Module | Its one job |
|---|---|
| `settings.py` | Read and check every setting. No other module reads the environment |
| `documents.py` | Step 1: read documents and split them |
| `search.py` | Step 2: find matching pieces |
| `prompt.py` | Step 3: write the instructions for the model |
| `model.py` | Step 4: talk to a model provider |
| `assistant.py` | Run the steps in order |
| `evaluation.py` | Decide what is right, and compare scores |
| `cli.py`, `evaluate_command.py` | The `handbook` command: read input and print results |
| `errors.py` | Problems we expect and can explain |

## Rules

1. **Only the command prints.** Other modules return values or raise an error, so the web API in lesson 11 can use them unchanged.
2. **Outside services stay behind an interface.** `ChatModel` in `model.py` hides the provider. Tests use a fake one.
3. **Expected problems are `HandbookAssistantError`s** with a message a person can act on. They never contain keys.
4. **A new package must earn its place.** Every package is one more thing to update and trust.
5. **We add a structure when we need it.** The modules sit side by side while there are few. When a part grows into several files, such as the API, it becomes its own folder.
