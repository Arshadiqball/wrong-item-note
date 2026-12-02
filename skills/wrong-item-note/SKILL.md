---
name: wrong-item-note
description: "Checks a wrong-item note against the order. Use when asking for the item you actually ordered."
license: MIT
---

# Wrong item

The item name and the order id are copied from the order.

This is for People who opened the box and found a different item. The script is the gate. Fix the draft until `pass` is true. Do not send, post, file, or submit it.

## Ask for

Paste the records first. The draft may use only names, dates, and amounts copied from those records.

Do not invent numbers, names, dates, or quotes. If an input is missing, ask for it.

## Draft

Use this shape. The file `examples/input.json` is a passing example.

```json
{
  "records": "Order 902. Ordered the blue kettle. Received a red mug.",
  "anchor": "wrong item",
  "fact": "order 902",
  "draft": "Order 902 sent the wrong item. I ordered the blue kettle and received a red mug."
}
```

## Check

From this skill directory:

```bash
python scripts/check.py check input.json
```

Read `pass` and `violations`. If `pass` is false, change the draft and run the script again. Do not delete a violation to make it pass.

## Show this, then stop

Show the draft and the record each number came from. Do not send it.

Ask: Ship it, or change it?
