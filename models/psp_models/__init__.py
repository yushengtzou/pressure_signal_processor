"""Python golden models for the pressure-signal-processing pipeline.

Two kinds of model per IP:
  *_float(...)    ideal floating-point reference — "what the math says"
  *_bitexact(...) integer model of the hardware's fixed-point behaviour — must match RTL bit-for-bit

The bit-exact model encodes the engineer's architecture decisions (Q-formats, where rounding and
saturation happen). Write it from docs/ip/<ip>/spec.md, NOT from the RTL.
"""
