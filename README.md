# wrong-item-note

People who opened the box and found a different item.

The item name and the order id are copied from the order.

The script is the gate. Claude drafts. The script accepts or rejects. Nothing is sent.

## Install

```bash
npx skills add Arshadiqball/wrong-item-note
```

Manual:

```bash
cp -r skills/wrong-item-note ~/.claude/skills/wrong-item-note
```

## Command

```bash
python skills/wrong-item-note/scripts/check.py check skills/wrong-item-note/examples/input.json
```

## Test

```bash
python -m unittest discover -s tests -v
```

Python 3.11 or newer. The standard library is enough.

## What it does not do

It does not send, post, submit, or log into an account. The last step is a question: ship it, or change it?
