"""Render the generator's ground truth as the documents a broker would send.

The layouts are our own. Nothing here reproduces a standard industry form.
"""

from uw_synth.documents.letter import render_broker_of_record_letter
from uw_synth.documents.model import (
    APPLICATION_STYLES,
    LOSS_RUN_LAYOUTS,
    SCHEDULE_FORMATS,
    SOV_FORMATS,
    Label,
    RenderedDocument,
    RenderedEmail,
    Variant,
)
from uw_synth.documents.package import (
    cycled_variant,
    default_variant,
    forward,
    render_combined,
    render_documents,
    render_email,
    render_late_loss_run,
    render_unrelated,
)

__all__ = [
    "APPLICATION_STYLES",
    "LOSS_RUN_LAYOUTS",
    "SCHEDULE_FORMATS",
    "SOV_FORMATS",
    "Label",
    "RenderedDocument",
    "RenderedEmail",
    "Variant",
    "cycled_variant",
    "default_variant",
    "forward",
    "render_broker_of_record_letter",
    "render_combined",
    "render_documents",
    "render_email",
    "render_late_loss_run",
    "render_unrelated",
]
