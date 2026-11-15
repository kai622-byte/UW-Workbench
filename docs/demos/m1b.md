# M1b. Design refresh

The workbench now looks like Build-Mode-Messenger: black, white and greys, with a
little Le Corbusier colour only where something needs a look, a little motion where
work is happening, and a light and a dark theme. Nothing a screen does or says has
changed: every label, button and flow is the one from M1.

## Try it

1. Open the review link and sign in as anyone.
2. At the foot of the menu (on a phone: at the bottom of the page) is **Theme**:
   **Light**, **Dark** or **Match my device**. Everyone starts on Match my device.
3. The choice is saved on your account, so it follows you to your phone or another
   computer. The sign-in page keeps the last choice made in that browser.
4. To see the motion, upload an email on the Intake page: while it is being read,
   three small blue dots rise in turn beside it. If your device is set to reduce
   motion, nothing moves.

## The colours

Colour appears only on a small mark, each with its own shape, and always with words
beside it, so the screens still read in black and white.

| Mark | Colour | Means | For example |
|---|---|---|---|
| filled dot | ochre | waits on you | an email to resolve, a value to check |
| ring, or three rising dots | ultramarine | in progress | an email being read, a document being read |
| diamond | burnt sienna | held | no language model configured, a reading not sure enough, mailbox not checked yet |
| triangle | vermilion | failed | a reading that failed, a mailbox check that failed, a failed check |
| tick | dark grey | done | a confirmed value, a processed email |

Text has one weight, never bold: a heading is larger, and labels and secondary lines
are a lighter grey. Everything else is grey: one dark button per screen for its main action, underlined
links, a grey fill for the selected item, and no shadows. Panels are the same colour
as the page, with outlines and dividers that barely show; only form fields have a
firmer edge, so they are easy to find. The dark theme
is warm charcoal with warm off-white text, and the marks brightened to glow.

A check that runs with every build (`web/src/design-rules.test.ts`) fails if a screen
uses a colour, shadow or gradient outside the theme, a mark colour outside the shared
marks, bold or medium-weight text, or text and marks below the WCAG AA contrast minimum in either
theme.

## Screens

Before is the M1 look. After is shown in both themes, on a laptop (1440 pixels wide)
and a phone (390 pixels wide). Screenshots were taken locally with the seeded book and
the sample inbox, without a language model.

### Sign-in

Who to work as. The page follows the theme last chosen in this browser.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-signin-light-desktop.png" alt="Sign-in before" width="100%"> | <img src="m1b/after-signin-light-desktop.png" alt="Sign-in after, light" width="100%"> | <img src="m1b/after-signin-dark-desktop.png" alt="Sign-in after, dark" width="100%"> |
| <img src="m1b/before-signin-light-phone.png" alt="Sign-in before, phone" width="100%"> | <img src="m1b/after-signin-light-phone.png" alt="Sign-in after, light, phone" width="100%"> | <img src="m1b/after-signin-dark-phone.png" alt="Sign-in after, dark, phone" width="100%"> |

### Work queue

Stages and lines are plain grey tags; the insured is an underlined link, not a coloured one. On a phone the sidebar becomes a bar on top.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-queue-light-desktop.png" alt="Work queue before" width="100%"> | <img src="m1b/after-queue-light-desktop.png" alt="Work queue after, light" width="100%"> | <img src="m1b/after-queue-dark-desktop.png" alt="Work queue after, dark" width="100%"> |
| <img src="m1b/before-queue-light-phone.png" alt="Work queue before, phone" width="100%"> | <img src="m1b/after-queue-light-phone.png" alt="Work queue after, light, phone" width="100%"> | <img src="m1b/after-queue-dark-phone.png" alt="Work queue after, dark, phone" width="100%"> |

### Submission

The one dark button is "Assign to me". Facts are in three shades of grey text.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-submission-light-desktop.png" alt="Submission before" width="100%"> | <img src="m1b/after-submission-light-desktop.png" alt="Submission after, light" width="100%"> | <img src="m1b/after-submission-dark-desktop.png" alt="Submission after, dark" width="100%"> |
| <img src="m1b/before-submission-light-phone.png" alt="Submission before, phone" width="100%"> | <img src="m1b/after-submission-light-phone.png" alt="Submission after, light, phone" width="100%"> | <img src="m1b/after-submission-dark-phone.png" alt="Submission after, dark, phone" width="100%"> |

### Review screen: extracted values

The open value is a grey fill; Confirm is the dark button. Status tags carry a mark only when they mean something: an ochre dot for "Check", a vermilion triangle for "Source not found", a tick for "Confirmed".

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-review-light-desktop.png" alt="Review screen: extracted values before" width="100%"> | <img src="m1b/after-review-light-desktop.png" alt="Review screen: extracted values after, light" width="100%"> | <img src="m1b/after-review-dark-desktop.png" alt="Review screen: extracted values after, dark" width="100%"> |
| <img src="m1b/before-review-light-phone.png" alt="Review screen: extracted values before, phone" width="100%"> | <img src="m1b/after-review-light-phone.png" alt="Review screen: extracted values after, light, phone" width="100%"> | <img src="m1b/after-review-dark-phone.png" alt="Review screen: extracted values after, dark, phone" width="100%"> |

### Review screen: PDF viewer

Documents are shown on white paper in both themes, as printed.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-review-pdf-light-desktop.png" alt="Review screen: PDF viewer before" width="100%"> | <img src="m1b/after-review-pdf-light-desktop.png" alt="Review screen: PDF viewer after, light" width="100%"> | <img src="m1b/after-review-pdf-dark-desktop.png" alt="Review screen: PDF viewer after, dark" width="100%"> |
| <img src="m1b/before-review-pdf-light-phone.png" alt="Review screen: PDF viewer before, phone" width="100%"> | <img src="m1b/after-review-pdf-light-phone.png" alt="Review screen: PDF viewer after, light, phone" width="100%"> | <img src="m1b/after-review-pdf-dark-phone.png" alt="Review screen: PDF viewer after, dark, phone" width="100%"> |

### Review screen: sheet viewer

A loss run that could not be read because no language model is set: a sienna diamond (held) with the reason.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-review-sheet-light-desktop.png" alt="Review screen: sheet viewer before" width="100%"> | <img src="m1b/after-review-sheet-light-desktop.png" alt="Review screen: sheet viewer after, light" width="100%"> | <img src="m1b/after-review-sheet-dark-desktop.png" alt="Review screen: sheet viewer after, dark" width="100%"> |
| <img src="m1b/before-review-sheet-light-phone.png" alt="Review screen: sheet viewer before, phone" width="100%"> | <img src="m1b/after-review-sheet-light-phone.png" alt="Review screen: sheet viewer after, light, phone" width="100%"> | <img src="m1b/after-review-sheet-dark-phone.png" alt="Review screen: sheet viewer after, dark, phone" width="100%"> |

### Intake

"No language model is configured" is held (sienna diamond); each email that needs a person has an ochre dot. The count beside Intake in the menu has the same dot.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-intake-light-desktop.png" alt="Intake before" width="100%"> | <img src="m1b/after-intake-light-desktop.png" alt="Intake after, light" width="100%"> | <img src="m1b/after-intake-dark-desktop.png" alt="Intake after, dark" width="100%"> |
| <img src="m1b/before-intake-light-phone.png" alt="Intake before, phone" width="100%"> | <img src="m1b/after-intake-light-phone.png" alt="Intake after, light, phone" width="100%"> | <img src="m1b/after-intake-dark-phone.png" alt="Intake after, dark, phone" width="100%"> |

### Intake: resolve form

The form opens with a gentle ease-in.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-intake-resolve-light-desktop.png" alt="Intake: resolve form before" width="100%"> | <img src="m1b/after-intake-resolve-light-desktop.png" alt="Intake: resolve form after, light" width="100%"> | <img src="m1b/after-intake-resolve-dark-desktop.png" alt="Intake: resolve form after, dark" width="100%"> |
| <img src="m1b/before-intake-resolve-light-phone.png" alt="Intake: resolve form before, phone" width="100%"> | <img src="m1b/after-intake-resolve-light-phone.png" alt="Intake: resolve form after, light, phone" width="100%"> | <img src="m1b/after-intake-resolve-dark-phone.png" alt="Intake: resolve form after, dark, phone" width="100%"> |

### Email page

Status, reasons it waits, the submission it opened and its attachments.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-email-light-desktop.png" alt="Email page before" width="100%"> | <img src="m1b/after-email-light-desktop.png" alt="Email page after, light" width="100%"> | <img src="m1b/after-email-dark-desktop.png" alt="Email page after, dark" width="100%"> |
| <img src="m1b/before-email-light-phone.png" alt="Email page before, phone" width="100%"> | <img src="m1b/after-email-light-phone.png" alt="Email page after, light, phone" width="100%"> | <img src="m1b/after-email-dark-phone.png" alt="Email page after, dark, phone" width="100%"> |

### Email page: attachment preview

Preview and Download are quiet buttons; the file name is an underlined link.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-email-preview-light-desktop.png" alt="Email page: attachment preview before" width="100%"> | <img src="m1b/after-email-preview-light-desktop.png" alt="Email page: attachment preview after, light" width="100%"> | <img src="m1b/after-email-preview-dark-desktop.png" alt="Email page: attachment preview after, dark" width="100%"> |
| <img src="m1b/before-email-preview-light-phone.png" alt="Email page: attachment preview before, phone" width="100%"> | <img src="m1b/after-email-preview-light-phone.png" alt="Email page: attachment preview after, light, phone" width="100%"> | <img src="m1b/after-email-preview-dark-phone.png" alt="Email page: attachment preview after, dark, phone" width="100%"> |

### Email page: delete

The confirm panel has a dark outline instead of red; "Delete for good" is the screen's one dark button.

| Before (M1) | After, light | After, dark |
|---|---|---|
| <img src="m1b/before-email-delete-light-desktop.png" alt="Email page: delete before" width="100%"> | <img src="m1b/after-email-delete-light-desktop.png" alt="Email page: delete after, light" width="100%"> | <img src="m1b/after-email-delete-dark-desktop.png" alt="Email page: delete after, dark" width="100%"> |
| <img src="m1b/before-email-delete-light-phone.png" alt="Email page: delete before, phone" width="100%"> | <img src="m1b/after-email-delete-light-phone.png" alt="Email page: delete after, light, phone" width="100%"> | <img src="m1b/after-email-delete-dark-phone.png" alt="Email page: delete after, dark, phone" width="100%"> |
