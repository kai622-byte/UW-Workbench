"""Intake: from a broker's email to proposed facts in front of a person.

The workbench always does these steps itself: capture the email, take the
attachments out, store every file unchanged, decide which submission it belongs
to, classify each document, hand it to the configured extraction provider,
check what comes back, and write the result as proposed facts for review.
"""
