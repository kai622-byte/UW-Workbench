"""Extraction providers: the functions that read values out of a document.

Two slots, each filled by one registered function chosen in configuration
(plan section 9a). Pipeline code asks `registry.provider_for(slot)` and never
calls a particular provider itself.
"""
