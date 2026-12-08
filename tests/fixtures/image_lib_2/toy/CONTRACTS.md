# Contracts of the hole-workflow fixture

## toy

Test fixture of the hole workflow (IMAGE-LIB-2). The skeleton is
`holed/toy.llmll` and the bodies are `fills/toy.sexp`. Sources:
`examples/y4m`.

### inc
- pre: `(>= x 0)`
- post: `(= result (+ x 1))`
- sig: `[x: int] -> int`
- does: `x` plus one. From `examples/y4m`, as a stand-in.

### ok3
- pre: `(and (>= i 0) (<= i (bytes-length buf)))`
- post: `(=> result (< i (bytes-length buf)))`
- sig: `[buf: bytes i: int] -> bool`
- does: True when byte `i` of `buf` is 3; false at the end of `buf`.
