# Documentation

Every file says at the top whether it is CURRENT, meaning it describes the system as it runs
today.

| directory | what it is | status |
|---|---|---|
| [setup/](setup/index.md) | environment and IDE setup | CURRENT |
| [contributing/](contributing/index.md) | code style, docstrings, [setup and toolchain](contributing/toolchain.md), [testing](contributing/testing.md), the [Python target](contributing/python-version.md) | CURRENT |
| [developer_reference/](developer_reference/index.md) | how the legacy packages are organised and run | CURRENT; each file retires when the package it describes is deleted |
| [decisions/](decisions/README.md) | the architecture decision records, one per theme, the source of truth for direction | CURRENT |
| [architecture/](architecture/errors.md) | how the system is built, one page per topic: [errors](architecture/errors.md) | CURRENT; each page marks what has not landed |
| [user_guide/](user_guide/index.md) | how an operation author uses the system's tools: [scratch space](user_guide/scratch.md) | CURRENT; each page marks what the runtime has not landed |
| [terminology.md](terminology.md) | the vocabulary: every project-specific term, its definition, and which document is authoritative on it | TARGET until the identifiers exist in `src/ag/`, as its header says |
