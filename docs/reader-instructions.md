# Reader instructions

Every outcome-label check, the selection check and the Jharkhand wording check used the same instructions for the model
readers. They are recorded here so a rerun uses the same ones. A reader sees only a blind sheet (item id and the last up
to 3,000 characters of an order), never the recorded outcome, a key or any other file.

> You are an independent expert reader checking bail-order outcomes. Input file: `<sheet path>` (UTF-8 with BOM; columns
> `item_id`, `order_end_wide`). Each row is the last up to 3,000 characters of an Indian High Court bail-related order.
> Read EVERY row yourself, carefully, and decide the outcome of the bail application from the operative part of the order
> (the final decision, not earlier history or quoted earlier orders):
>
> - **granted** = the bail / anticipatory bail application is allowed or granted, or the applicant is directed to be
>   released on bail.
> - **denied** = the application is rejected, dismissed or refused on its merits.
> - **unclear** = after reading the whole text there is still no clear operative decision, or it is withdrawn, closed,
>   infructuous, dismissed for default or non-prosecution, partly allowed, disposed with directions only, or otherwise not
>   a clear grant or denial.
>
> Rules: read each row by eye. Do NOT write a keyword/regex classifier or any script that decides labels. Open ONLY the
> sheet file named above; never open, list or read any other file in the artifacts or data folders, so you stay blind to
> everything else. Do not copy order text or any name into your final reply. Write your answer to `<labels path>` with
> header `item_id,model_label` and one row per item (every item in the sheet; values only granted, denied or unclear).
> Final reply: one line only, the row count written and how many of each label.

## Who read what

- **First reader:** one Claude Sonnet reader per court sheet.
- **Second reader:** one Claude Opus reader, blind to the first reader, on every item where the first reader and the
  recorded label differ plus 20 random items where they agree (seed 20261027), or, in the selection and wording checks,
  on the items described in the dated amendment for that check.
- Both readers are Claude models and may share blind spots. **No person has read these orders.** Order text was not sent
  to any other provider.

## If you rerun it with a person or another model

Fill `labels.csv` (or the owner's `human_label` column in the spot-check sheets) with the same three answers. Scores
from a person take precedence over model labels. Sheets contain order text: do not share or upload them.
