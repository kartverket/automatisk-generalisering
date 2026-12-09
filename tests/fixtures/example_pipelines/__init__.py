"""The worked examples: two pipelines, their operations, tuning and identities.

What: a road pipeline of three stages and a building pipeline of two, written against
the ports, with the sources, products and classification policy they share. They are
test fixtures: the stage tests run the building selection stage through the stage entry
on both adapters, the surface-completeness run executes every operation of every stage
against the recording spy, and the declaration tests build calls from them. They import
`ag` and each other as `tests.fixtures.example_pipelines.*`, never as `ag.*`, so nothing
under `ag` can depend on them.

Why: an operation that calls a method no port declares is kept, with the call marked for
the type checker and listed by the surface-completeness run, because the fixtures are the
inventory of what the ports still have to offer. A static test holds the marked calls
equal to the undeclared ones, so each mark goes when its method is declared.
"""
