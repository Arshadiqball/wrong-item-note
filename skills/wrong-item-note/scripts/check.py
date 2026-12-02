#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

"""Shared gate used by every generated skill. Each repo copies this file."""
import calendar
import re
from datetime import date

STOP = {
    "a", "an", "the", "and", "or", "but", "if", "then", "for", "to", "of", "in",
    "on", "at", "by", "with", "from", "as", "is", "are", "was", "were", "be",
    "been", "it", "this", "that", "these", "those", "i", "you", "we", "they",
    "he", "she", "my", "your", "our", "their", "me", "us", "them", "do", "does",
    "did", "can", "could", "should", "would", "will", "just", "so", "than",
    "too", "very", "about", "into", "over", "after", "before", "not", "no",
    "yes", "what", "when", "where", "who", "why", "how", "which", "have", "has",
    "had", "its", "all", "any", "also", "than", "then", "your", "you're",
}


def fold(text: object) -> str:
    return str(text).casefold().replace("’", "'").replace("`", "'")


def blank(value: object) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    if isinstance(value, (list, dict)) and len(value) == 0:
        return True
    return False


def words_of(text: object) -> list[str]:
    return re.findall(r"[a-z0-9']+", fold(text))


def content_words(text: object, shortest: int = 3) -> list[str]:
    found = []
    for word in words_of(text):
        if word in STOP or len(word) < shortest or word in found:
            continue
        found.append(word)
    return found


def numerals(text: object) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", str(text))


def sentences(text: object) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", str(text).strip())
    return [part.strip() for part in parts if part.strip()]


def bare(text: object) -> str:
    return re.sub(r"\s+", " ", fold(text).strip(" .!?")).strip()


def page_sentences(text: object) -> list[str]:
    return [bare(part) for part in sentences(text)]


def has_phrase(text: object, phrase: object) -> bool:
    if blank(phrase):
        return False
    return re.search(rf"\b{re.escape(fold(phrase))}\b", fold(text)) is not None


def count_phrase(text: object, phrase: object) -> int:
    if blank(phrase):
        return 0
    return len(re.findall(rf"\b{re.escape(fold(phrase))}\b", fold(text)))


def num_str(value: object) -> str:
    if isinstance(value, bool):
        raise ValueError("number required")
    if isinstance(value, str):
        value = value.strip().replace(",", "").lstrip("$")
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


def as_float(value: object, label: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} must be a number")
    if isinstance(value, str):
        value = value.strip().replace(",", "").lstrip("$")
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc


def as_date(value: object) -> date:
    if not isinstance(value, str):
        raise ValueError("date must be YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("date must be YYYY-MM-DD") from exc


def add_months(value: date, months: int) -> date:
    index = value.month - 1 + months
    year = value.year + index // 12
    month = index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def clock_seconds(value: object) -> int:
    text = str(value).strip()
    parts = text.split(":")
    if not 2 <= len(parts) <= 3 or not all(part.isdigit() for part in parts):
        raise ValueError("time must be HH:MM or HH:MM:SS")
    nums = [int(part) for part in parts]
    if len(nums) == 2 and nums[0] <= 24:
        return nums[0] * 3600 + nums[1] * 60
    if len(nums) == 2:
        return nums[0] * 60 + nums[1]
    return nums[0] * 3600 + nums[1] * 60 + nums[2]


def minutes_of(value: object) -> int:
    text = str(value).strip()
    hour, minute = text.split(":")
    return int(hour) * 60 + int(minute)


def dollar_amounts(text: object) -> list[float]:
    return [float(raw) for raw in re.findall(r"\$\s*(\d+(?:\.\d+)?)", str(text))]


def rel_luminance(hex_color: str) -> float:
    color = hex_color.strip().lstrip("#")
    if len(color) != 6 or any(char not in "0123456789abcdefABCDEF" for char in color):
        raise ValueError("color must be a #RRGGBB hex")
    channels = [int(color[index:index + 2], 16) / 255 for index in (0, 2, 4)]

    def adjust(channel: float) -> float:
        if channel <= 0.04045:
            return channel / 12.92
        return ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (adjust(channel) for channel in channels)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(front: str, back: str) -> float:
    lighter = max(rel_luminance(front), rel_luminance(back))
    darker = min(rel_luminance(front), rel_luminance(back))
    return (lighter + 0.05) / (darker + 0.05)


def lookup(packet: dict, rule: dict, key: str, default=None):
    if key in rule:
        return rule[key]
    field = rule.get(key + "_field")
    if field:
        return packet.get(field, default)
    return default


def run(packet: dict, rules: list[dict]) -> dict:
    violations: list[str] = []

    def fail(message: str) -> None:
        if message not in violations:
            violations.append(message)

    for rule in rules:
        op = rule.get("op")
        try:
            if op == "required":
                for field in rule["fields"]:
                    value = packet.get(field)
                    if blank(value) and value is not False and value != 0:
                        fail(f"{field} required")
            elif op == "words":
                value = packet.get(rule["field"])
                if blank(value):
                    continue
                count = len(str(value).split())
                if "min" in rule and count < rule["min"]:
                    fail(f"{rule['field']} word count is short")
                if "max" in rule and count > rule["max"]:
                    fail(f"{rule['field']} word count is long")
                if "max_field" in rule:
                    limit = packet.get(rule["max_field"])
                    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
                        fail(f"{rule['max_field']} is out of range")
                    elif count > limit:
                        fail(f"{rule['field']} word count is long")
            elif op == "chars":
                value = packet.get(rule["field"])
                if blank(value):
                    continue
                count = len(str(value))
                if "min" in rule and count < rule["min"]:
                    fail(f"{rule['field']} character count is short")
                if "max" in rule and count > rule["max"]:
                    fail(f"{rule['field']} character count is long")
            elif op == "banned":
                value = packet.get(rule["field"])
                phrases = list(rule.get("phrases", []))
                if rule.get("from_list"):
                    phrases.extend(packet.get(rule["from_list"], []))
                if blank(value):
                    continue
                for phrase in phrases:
                    if has_phrase(value, phrase):
                        fail(f"banned phrase in {rule['field']}")
                        break
            elif op == "numbers_from":
                value = packet.get(rule["field"])
                source = packet.get(rule["source"], "")
                if blank(value):
                    continue
                allowed = set(numerals(source))
                for number in numerals(value):
                    if number not in allowed:
                        fail(f"number in {rule['field']} is not in the source")
                        break
            elif op == "include_words":
                source = packet.get(rule["source"], "")
                value = fold(packet.get(rule["field"], "")).replace("_", " ")
                missing = [word for word in content_words(source) if not has_phrase(value, word)]
                if missing:
                    fail(f"missing word in {rule['field']}")
            elif op == "questions":
                value = packet.get(rule["field"], "")
                count = str(value).count("?")
                if "exact" in rule and count != rule["exact"]:
                    fail(f"{rule['field']} question count")
                if "min" in rule and count < rule["min"]:
                    fail(f"{rule['field']} question count")
                if "max" in rule and count > rule["max"]:
                    fail(f"{rule['field']} question count")
            elif op == "labels":
                value = fold(packet.get(rule["field"], ""))
                labels = list(rule.get("labels", []))
                if rule.get("from_list"):
                    labels.extend(packet.get(rule["from_list"], []))
                for label in labels:
                    if fold(label) not in value:
                        fail(f"missing label in {rule['field']}")
                        break
            elif op == "no_digits":
                value = packet.get(rule["field"], "")
                if numerals(value):
                    fail(f"digit in {rule['field']}")
            elif op == "enum":
                value = packet.get(rule["field"])
                if value not in rule["values"]:
                    fail(f"{rule['field']} is not an allowed value")
            elif op == "regex":
                value = str(packet.get(rule["field"], "")).strip()
                if not re.fullmatch(rule["pattern"], value):
                    fail(f"{rule['field']} format")
            elif op == "not_equal":
                if fold(packet.get(rule["a"], "")) == fold(packet.get(rule["b"], "")):
                    fail(f"{rule['a']} must differ from {rule['b']}")
            elif op == "number_cmp":
                left = as_float(packet.get(rule["field"]), rule["field"])
                right = as_float(rule["const"], "const") if "const" in rule else as_float(packet.get(rule["other"]), rule["other"])
                ok = {">=": left >= right, "<=": left <= right, ">": left > right, "<": left < right, "==": left == right}[rule["cmp"]]
                if not ok:
                    fail(f"{rule['field']} is out of range")
            elif op == "int_range":
                value = packet.get(rule["field"])
                if isinstance(value, bool) or not isinstance(value, int) or not rule["min"] <= value <= rule["max"]:
                    fail(f"{rule['field']} is out of range")
            elif op == "phrase_count":
                phrase = rule.get("phrase", packet.get(rule.get("phrase_field", ""), ""))
                count = count_phrase(packet.get(rule["field"], ""), phrase)
                if count != rule["exact"]:
                    fail(f"phrase count in {rule['field']}")
            elif op == "contains":
                if fold(rule["phrase"]) not in fold(packet.get(rule["field"], "")):
                    fail(f"{rule['field']} is missing a required phrase")
            elif op == "contains_field":
                phrase = packet.get(rule["source"], "")
                if blank(phrase) or fold(phrase) not in fold(packet.get(rule["field"], "")):
                    fail(f"{rule['field']} is missing a required phrase")
            elif op == "not_contain":
                if fold(rule["phrase"]) in fold(packet.get(rule["field"], "")):
                    fail(f"banned phrase in {rule['field']}")
            elif op == "contains_any":
                value = fold(packet.get(rule["field"], ""))
                if not any(fold(phrase) in value for phrase in rule["phrases"]):
                    fail(f"{rule['field']} is missing a required phrase")
            elif op == "first_sentence_has":
                value = str(packet.get(rule["field"], "")).strip()
                first = sentences(value)[:1] or [value]
                anchors = content_words(packet.get(rule["source"], ""))
                if anchors and not any(has_phrase(first[0], word) for word in anchors):
                    fail(f"first sentence of {rule['field']}")
            elif op == "substring_field":
                needle = bare(packet.get(rule["field"], ""))
                hay = fold(packet.get(rule["source"], ""))
                if not needle or needle not in hay:
                    fail(f"{rule['field']} is not in the source")
            elif op == "not_substring":
                if bare(packet.get(rule["source"], "")) and bare(packet.get(rule["source"], "")) in fold(packet.get(rule["field"], "")):
                    fail(f"{rule['field']} repeats the source")
            elif op == "string_list":
                value = packet.get(rule["field"])
                if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
                    fail(f"{rule['field']} list")
                    continue
                if "min" in rule and len(value) < rule["min"]:
                    fail(f"{rule['field']} list")
                if "max" in rule and len(value) > rule["max"]:
                    fail(f"{rule['field']} list")
                if rule.get("unique") and len({fold(item) for item in value}) != len(value):
                    fail(f"duplicate in {rule['field']}")
            elif op == "list_items":
                value = packet.get(rule["field"])
                if not isinstance(value, list):
                    fail(f"{rule['field']} list")
                    continue
                if "min" in rule and len(value) < rule["min"]:
                    fail(f"{rule['field']} list")
                if "max" in rule and len(value) > rule["max"]:
                    fail(f"{rule['field']} list")
                seen = set()
                for item in value:
                    if not isinstance(item, dict):
                        fail(f"{rule['field']} list")
                        continue
                    for key in rule.get("keys", []):
                        if blank(item.get(key)) and item.get(key) != 0:
                            fail(f"{rule['field']} is missing {key}")
                    for key, roster in rule.get("member", {}).items():
                        allowed = packet.get(roster, [])
                        if item.get(key) not in allowed:
                            fail(f"{key} is not on the roster")
                    unique = rule.get("unique")
                    if unique:
                        marker = fold(item.get(unique, ""))
                        if marker in seen:
                            fail(f"duplicate in {rule['field']}")
                        seen.add(marker)
            elif op == "choice_in":
                choices = rule.get("values", packet.get(rule.get("choices", ""), []))
                if packet.get(rule["field"]) not in choices:
                    fail(f"{rule['field']} is not one of the choices")
            elif op == "choice_each":
                choices = set(rule.get("values", packet.get(rule.get("choices", ""), [])))
                for item in packet.get(rule["list"], []):
                    if not isinstance(item, dict) or item.get(rule["key"]) not in choices:
                        fail(f"{rule['key']} is not one of the choices")
                        break
            elif op == "covers_choices":
                choices = list(rule.get("values", packet.get(rule.get("choices", ""), [])))
                found = [item.get(rule["key"]) for item in packet.get(rule["list"], []) if isinstance(item, dict)]
                if sorted(found, key=str) != sorted(choices, key=str) or len(found) != len(choices):
                    fail(f"{rule['list']} does not cover every choice")
            elif op == "subset":
                allow = set(packet.get(rule["allow"], []))
                for item in packet.get(rule["list"], []):
                    if item not in allow:
                        fail(f"{rule['list']} is outside the allowed set")
                        break
            elif op == "disjoint":
                left = packet.get(rule["a"], [])
                right = packet.get(rule["b"], [])
                if set(map(fold, left)) & set(map(fold, right)):
                    fail(f"{rule['a']} overlaps {rule['b']}")
            elif op == "substring_items":
                source = fold(packet.get(rule["source"], ""))
                for item in packet.get(rule["list"], []):
                    text = item if isinstance(item, str) else item.get(rule.get("key", "text"), "")
                    if bare(text) not in source:
                        fail(f"{rule['list']} is not in the source")
                        break
            elif op == "sentence_items":
                allowed = set(page_sentences(packet.get(rule["source"], "")))
                for item in packet.get(rule["list"], []):
                    if bare(item) not in allowed:
                        fail(f"{rule['list']} is not a sentence from the source")
                        break
            elif op == "each_substring":
                source = fold(packet.get(rule["source"], ""))
                for item in packet.get(rule["list"], []):
                    text = item.get(rule["key"], "") if isinstance(item, dict) else item
                    if not bare(text) or bare(text) not in source:
                        fail(f"{rule['key']} is not in the source")
                        break
            elif op == "each_ends":
                for item in packet.get(rule["list"], []):
                    if not str(item).strip().endswith(rule["suffix"]):
                        fail(f"{rule['list']} ending")
                        break
            elif op == "each_contains_word_from":
                anchors = content_words(packet.get(rule["source"], ""))
                for item in packet.get(rule["list"], []):
                    if anchors and not any(has_phrase(item, word) for word in anchors):
                        fail(f"{rule['list']} misses the source")
                        break
            elif op == "prefixes":
                allowed = tuple(rule["prefixes"])
                for item in packet.get(rule["list"], []):
                    if not str(item).startswith(allowed):
                        fail(f"{rule['list']} prefix")
                        break
            elif op == "banned_in_list":
                phrases = list(rule.get("phrases", []))
                if rule.get("from_list"):
                    phrases.extend(packet.get(rule["from_list"], []))
                for item in packet.get(rule["list"], []):
                    text = item if isinstance(item, str) else " ".join(str(item.get(key, "")) for key in item)
                    if any(fold(phrase) in fold(text) for phrase in phrases):
                        fail(f"banned phrase in {rule['list']}")
                        break
            elif op == "sum_field":
                total = 0.0
                for item in packet.get(rule["list"], []):
                    total += as_float(item.get(rule["key"]), rule["key"])
                target = as_float(packet.get(rule["equals"]), rule["equals"])
                if round(total, 2) != round(target, 2):
                    fail(f"{rule['list']} sum")
            elif op == "sum_numbers":
                total = sum(as_float(packet.get(field), field) for field in rule["fields"])
                if round(total, 2) != round(as_float(packet.get(rule["equals"]), rule["equals"]), 2):
                    fail(f"{rule['equals']} sum")
            elif op == "len_equals":
                if len(packet.get(rule["list"], [])) != packet.get(rule["field"]):
                    fail(f"{rule['list']} count")
            elif op == "list_has":
                values = [item.get(rule["key"]) if isinstance(item, dict) else item for item in packet.get(rule["list"], [])]
                if rule["value"] not in values:
                    fail(f"{rule['list']} is missing {rule['value']}")
            elif op == "cover":
                terms = packet.get(rule["terms"], [])
                text = fold(packet.get(rule["text"], ""))
                gaps = packet.get(rule["gaps"], [])
                if not isinstance(terms, list) or not isinstance(gaps, list):
                    fail("gap list")
                    continue
                for term in terms:
                    if fold(term) not in text and term not in gaps:
                        fail("gap list misses a term")
                for gap in gaps:
                    if gap not in terms:
                        fail("gap is not a required term")
                    elif fold(gap) in text:
                        fail("gap is already covered")
            elif op == "address_questions":
                found = False
                for sentence in sentences(packet.get(rule["source"], "")):
                    if "?" not in sentence:
                        continue
                    found = True
                    anchors = content_words(sentence, 4) or content_words(sentence, 3)
                    if anchors and not any(has_phrase(packet.get(rule["reply"], ""), word) for word in anchors):
                        fail("reply does not address the question")
                        break
                if not found:
                    fail("reply does not address the question")
            elif op == "date_order":
                left = as_date(packet.get(rule["earlier"]))
                right = as_date(packet.get(rule["later"]))
                if rule.get("strict"):
                    ok = left < right
                else:
                    ok = left <= right
                if not ok:
                    fail("date order")
            elif op == "item_date_order":
                origin = as_date(packet.get(rule["other"]))
                for item in packet.get(rule["list"], []):
                    current = as_date(item.get(rule["key"]))
                    if current < origin:
                        fail("date order")
                        break
            elif op == "sorted_times":
                stamps = []
                for item in packet.get(rule["list"], []):
                    stamps.append(clock_seconds(item.get(rule["key"])))
                if stamps != sorted(stamps) or len(stamps) != len(set(stamps)):
                    fail("time order")
            elif op == "chapters":
                rows = packet.get(rule["list"], [])
                if len(rows) < 3:
                    fail("chapter list")
                    continue
                stamps = [clock_seconds(item.get("at")) for item in rows]
                titles = [fold(item.get("title", "")) for item in rows]
                if rule.get("zero_start") and stamps[0] != 0:
                    fail("chapter must start at 00:00")
                if stamps != sorted(stamps) or len(set(stamps)) != len(stamps):
                    fail("time order")
                if any(not title for title in titles) or len(set(titles)) != len(titles):
                    fail("duplicate chapter title")
                duration = packet.get(rule["duration"])
                if isinstance(duration, (int, float)) and stamps[-1] > float(duration):
                    fail("chapter passes the duration")
            elif op == "phase_names":
                rows = packet.get(rule["list"], [])
                names = [item.get("name") if isinstance(item, dict) else None for item in rows]
                if names != rule["names"]:
                    fail("phase order")
                forbid = rule.get("forbid", {})
                for item in rows:
                    if not isinstance(item, dict):
                        continue
                    for phrase in forbid.get(item.get("name"), []):
                        if fold(phrase) in fold(item.get(rule.get("text_key", "note"), "")):
                            fail("banned phrase in phase")
            elif op == "semver":
                current = tuple(int(part) for part in str(packet.get(rule["current"])).split("."))
                nxt = tuple(int(part) for part in str(packet.get(rule["next"])).split("."))
                level = packet.get(rule["level"])
                expected = {
                    "patch": (current[0], current[1], current[2] + 1),
                    "minor": (current[0], current[1] + 1, 0),
                    "major": (current[0] + 1, 0, 0),
                }.get(level)
                if expected != nxt:
                    fail("semver bump")
            elif op == "warranty":
                end = add_months(as_date(packet.get(rule["purchase"])), int(packet.get(rule["months"])))
                if end.isoformat() != packet.get(rule["stated"]):
                    fail("warranty end date")
            elif op == "contrast":
                ratio = contrast_ratio(str(packet.get(rule["front"])), str(packet.get(rule["back"])))
                if ratio < float(rule.get("minimum", 4.5)):
                    fail("contrast ratio")
            elif op == "sentence_length":
                rows = sentences(packet.get(rule["field"], ""))
                if not rows or any(len(row.split()) > rule["max_words"] for row in rows):
                    fail(f"{rule['field']} sentence length")
            elif op == "urls":
                found = re.findall(r"https?://\S+", str(packet.get(rule["field"], "")))
                if len(found) != rule["exact"]:
                    fail(f"{rule['field']} url count")
            elif op == "hashtags":
                tags = re.findall(r"#([A-Za-z0-9_]+)", str(packet.get(rule["field"], "")))
                if len(tags) > rule["max"]:
                    fail("hashtag count")
                allow = {str(tag).lstrip("#").casefold() for tag in packet.get(rule["allow"], [])}
                if any(tag.casefold() not in allow for tag in tags):
                    fail("hashtag is not allowed")
            elif op == "prefix_contains":
                prefix = str(packet.get(rule["field"], ""))[: rule["chars"]]
                if fold(packet.get(rule["phrase_field"], "")) not in fold(prefix):
                    fail(f"opening of {rule['field']}")
            elif op == "dollar_count":
                if len(dollar_amounts(packet.get(rule["field"], ""))) != rule["exact"]:
                    fail(f"{rule['field']} dollar count")
            elif op == "dollar_min":
                amounts = dollar_amounts(packet.get(rule["field"], ""))
                floor = as_float(packet.get(rule["other"]), rule["other"])
                if not amounts or min(amounts) < floor:
                    fail(f"{rule['field']} is under the floor")
            elif op == "money_lock":
                amounts = dollar_amounts(packet.get(rule["field"], ""))
                expected = packet.get(rule["amount"])
                if expected in (None, ""):
                    if amounts:
                        fail(f"{rule['field']} dollar count")
                else:
                    target = as_float(expected, rule["amount"])
                    if amounts != [target]:
                        fail(f"{rule['field']} dollar count")
            elif op == "number_in_text":
                token = num_str(packet.get(rule["number_field"]))
                if token not in str(packet.get(rule["field"], "")):
                    fail(f"{rule['field']} is missing the number")
            elif op == "banned_unless":
                source = packet.get(rule["source"], "")
                value = packet.get(rule["field"], "")
                for phrase in rule["phrases"]:
                    if has_phrase(value, phrase) and not has_phrase(source, phrase):
                        fail(f"banned phrase in {rule['field']}")
                        break
            elif op == "item_chars":
                for item in packet.get(rule["list"], []):
                    text = item if isinstance(item, str) else ""
                    if "max" in rule and len(text) > rule["max"]:
                        fail(f"{rule['list']} character count is long")
                        break
            elif op == "list_head_contains":
                items = packet.get(rule["list"], [])
                head = items[0] if items and isinstance(items[0], str) else ""
                if fold(packet.get(rule["source"], "")) not in fold(head):
                    fail(f"{rule['list']} is missing a required phrase")
            elif op == "last_item_contains":
                items = packet.get(rule["list"], [])
                last = items[-1].get(rule["key"], "") if items and isinstance(items[-1], dict) else ""
                if fold(packet.get(rule["source"], "")) not in fold(last):
                    fail(f"{rule['key']} is missing a required phrase")
            elif op == "not_equal_any":
                value = fold(packet.get(rule["field"], ""))
                for item in packet.get(rule["list"], []):
                    if fold(item) == value:
                        fail(f"{rule['field']} must differ from {rule['list']}")
                        break
            elif op == "if_neq":
                if packet.get(rule["field"]) != rule["equals"]:
                    then = rule.get("then_choice")
                    if then and packet.get(then["field"]) not in packet.get(then["choices"], []):
                        fail(f"{then['field']} is not on the roster")
            elif op == "if_eq":
                if packet.get(rule["field"]) == rule["equals"]:
                    then = rule.get("then_contains")
                    if then and fold(then["phrase"]) not in fold(packet.get(then["field"], "")):
                        fail(f"{then['field']} is missing a required phrase")
                    then_eq = rule.get("then_eq")
                    if then_eq and packet.get(then_eq["field"]) != then_eq["equals"]:
                        fail(f"{then_eq['field']} is not an allowed value")
            elif op == "members_subset":
                allowed = set(packet.get(rule["roster"], []))
                for item in packet.get(rule["list"], []):
                    values = item.get(rule["key"], []) if isinstance(item, dict) else []
                    if not isinstance(values, list) or any(value not in allowed for value in values):
                        fail(f"{rule['key']} is not on the roster")
                        break
            elif op == "supported_themes":
                verbatims = [fold(item) for item in packet.get(rule["verbatims"], [])]
                themes = packet.get(rule["themes"], [])
                if not isinstance(themes, list) or len(themes) > rule.get("max", 3) or not themes:
                    fail("theme support")
                    continue
                for theme in themes:
                    count = sum(1 for text in verbatims if fold(theme) in text)
                    if count < rule.get("min_df", 2):
                        fail("theme support")
                        break
            elif op == "subscription_cut":
                cutoff = as_date(packet.get(rule["cutoff"]))
                subs = packet.get(rule["subs"], [])
                cut = set(packet.get(rule["cut"], []))
                keep = set(packet.get(rule["keep"], []))
                names = [item.get("name") for item in subs]
                if set(names) != cut | keep or cut & keep:
                    fail("subscription split")
                    continue
                savings = 0.0
                for item in subs:
                    used = as_date(item.get("last_used"))
                    if item.get("name") in cut:
                        if used >= cutoff:
                            fail("subscription split")
                        savings += as_float(item.get("amount"), "amount")
                    elif used < cutoff:
                        fail("subscription split")
                if round(savings, 2) != round(as_float(packet.get(rule["savings"]), "savings"), 2):
                    fail("savings sum")
            elif op == "envelope":
                caps = {item.get("category"): as_float(item.get("cap"), "cap") for item in packet.get(rule["envelopes"], [])}
                spent: dict[str, float] = {}
                for item in packet.get(rule["spends"], []):
                    category = item.get("category")
                    amount = as_float(item.get("amount"), "amount")
                    if category not in caps or amount < 0:
                        fail("envelope")
                        break
                    spent[category] = spent.get(category, 0.0) + amount
                else:
                    if any(total > caps[category] + 1e-9 for category, total in spent.items()):
                        fail("envelope")
            elif op == "pantry":
                pantry = set(packet.get(rule["pantry"], []))
                shop = set(packet.get(rule["shop"], []))
                if pantry & shop:
                    fail("pantry overlap")
                    continue
                used = set()
                for meal in packet.get(rule["meals"], []):
                    for ingredient in meal.get("ingredients", []):
                        used.add(ingredient)
                        if ingredient not in pantry and ingredient not in shop:
                            fail("missing ingredient")
                if any(ingredient not in used for ingredient in shop):
                    fail("unused shop item")
            elif op == "progressive":
                if packet.get(rule.get("deload", "deload")) is True:
                    continue
                last: dict[str, tuple[float, float]] = {}
                for item in packet.get(rule["list"], []):
                    lift = str(item.get("lift"))
                    weight = as_float(item.get("weight"), "weight")
                    reps = as_float(item.get("reps"), "reps")
                    previous = last.get(lift)
                    if previous and (weight < previous[0] or (weight == previous[0] and reps <= previous[1])):
                        fail("progressive overload")
                        break
                    last[lift] = (weight, reps)
            elif op == "sleep_week":
                nights = packet.get(rule["list"], [])
                if len(nights) != 7:
                    fail("sleep week")
                    continue
                hours = []
                for night in nights:
                    value = as_float(night.get("hours"), "hours")
                    if not 0 < value <= 14:
                        fail("sleep hours")
                    clock_seconds(night.get("bedtime"))
                    hours.append(value)
                median = sorted(hours)[len(hours) // 2]
                if median < rule.get("minimum_median", 7) and "enough" in fold(packet.get(rule["summary"], "")):
                    fail("sleep median")
            elif op == "headings":
                rows = packet.get(rule["list"], [])
                levels = []
                texts = []
                for item in rows:
                    levels.append(int(item.get("level")))
                    texts.append(fold(item.get("text", "")))
                if levels.count(1) != 1:
                    fail("exactly one h1")
                if any(levels[index + 1] > levels[index] + 1 for index in range(len(levels) - 1)):
                    fail("skipped heading level")
                if any(not text for text in texts) or len(set(texts)) != len(texts):
                    fail("duplicate heading")
            elif op == "author_closure":
                essay = fold(packet.get(rule["essay"], ""))
                bibliography = packet.get(rule["bibliography"], [])
                mentioned = packet.get(rule["mentioned"], [])
                if not isinstance(bibliography, list) or len(bibliography) < 3:
                    fail("bibliography")
                for author in mentioned:
                    if author not in bibliography or fold(author) not in essay:
                        fail("author is not in the bibliography")
                        break
            elif op == "focus_block":
                blocks = packet.get(rule["blocks"], [])
                meetings = packet.get(rule["meetings"], [])
                minimum = rule.get("minimum", 90)
                focus = [block for block in blocks if block.get("kind") == "focus"]
                if not any(minutes_of(block["end"]) - minutes_of(block["start"]) >= minimum for block in focus):
                    fail("focus block")
                for block in focus:
                    start, end = minutes_of(block["start"]), minutes_of(block["end"])
                    for meeting in meetings:
                        left, right = minutes_of(meeting["start"]), minutes_of(meeting["end"])
                        if start < right and left < end:
                            fail("meeting overlaps focus")
                            break
            elif op == "sev_commander":
                if packet.get(rule["severity"]) == "sev1":
                    commander = packet.get(rule["commander"])
                    if commander not in packet.get(rule["roster"], []):
                        fail("commander is not on the roster")
            elif op == "empty_context":
                context = packet.get(rule["context"], "")
                reply = str(packet.get(rule["reply"], "")).strip()
                if blank(context) and reply != rule["expected"]:
                    fail("empty context reply")
            elif op == "checks_required":
                rows = {item.get("id"): item.get("done") for item in packet.get(rule["list"], []) if isinstance(item, dict)}
                for required in rule["ids"]:
                    if rows.get(required) is not True:
                        fail(f"checklist missing {required}")
            elif op == "return_window":
                end = as_date(packet.get(rule["ordered"]))
                end = date.fromordinal(end.toordinal() + int(packet.get(rule["days"])))
                today = as_date(packet.get(rule["today"]))
                reply = fold(packet.get(rule["reply"], ""))
                if today > end:
                    if "closed" not in reply or "refund" in reply:
                        fail("return window")
                elif "open" not in reply or end.isoformat() not in str(packet.get(rule["reply"], "")):
                    fail("return window")
            elif op == "item_floor":
                floor = as_float(packet.get(rule["floor"]), "floor")
                for item in packet.get(rule["list"], []):
                    if as_float(item.get(rule["key"]), rule["key"]) < floor:
                        fail("under the floor")
                        break
            elif op == "increasing":
                values = [as_float(item.get(rule["key"]), rule["key"]) for item in packet.get(rule["list"], [])]
                if any(values[index] >= values[index + 1] for index in range(len(values) - 1)):
                    fail("values must increase")
            elif op == "receipt_over":
                threshold = as_float(packet.get(rule["threshold"]), "threshold")
                for item in packet.get(rule["list"], []):
                    amount = as_float(item.get("amount"), "amount")
                    if amount >= threshold and blank(item.get("receipt")):
                        fail("receipt note required")
                        break
            elif op == "floor_from":
                rates = packet.get(rule["rates"], [])
                if not isinstance(rates, list) or not rates:
                    fail("rates required")
                    continue
                floor = min(as_float(rate, "rate") for rate in rates[-10:])
                ask = as_float(packet.get(rule["ask"]), rule["ask"])
                stated = as_float(packet.get(rule["stated"]), rule["stated"])
                if stated != floor:
                    fail("floor does not match the rates")
                if ask < floor:
                    fail("under the floor")
            elif op == "item_number_cmp":
                for item in packet.get(rule["list"], []):
                    left = as_float(item.get(rule["key"]), rule["key"])
                    if left < float(rule["min"]):
                        fail(f"{rule['key']} is out of range")
                        break
            elif op == "item_int_range":
                for item in packet.get(rule["list"], []):
                    value = item.get(rule["key"]) if isinstance(item, dict) else item
                    if isinstance(value, bool) or not isinstance(value, int) or not rule["min"] <= value <= rule["max"]:
                        fail(f"{rule['key']} is out of range")
                        break
            elif op == "fact_side":
                pages = {"a": packet.get(rule.get("a", "page_a"), ""), "b": packet.get(rule.get("b", "page_b"), "")}
                for item in packet.get(rule["list"], []):
                    side = item.get("side") if isinstance(item, dict) else None
                    text = item.get("text", "") if isinstance(item, dict) else ""
                    if bare(text) not in fold(pages.get(side, "")):
                        fail("not in the source")
                        break
            elif op == "contains_one":
                choices = packet.get(rule["choices"], [])
                text = fold(packet.get(rule["field"], ""))
                if not any(fold(choice) in text for choice in choices):
                    fail(f"{rule['field']} is missing a required phrase")
            elif op == "item_before":
                ceiling = as_date(packet.get(rule["ceiling"]))
                for item in packet.get(rule["list"], []):
                    if as_date(item.get(rule["key"])) > ceiling:
                        fail("date order")
                        break
            elif op == "item_has_digit":
                key = rule.get("key")
                for item in packet.get(rule["list"], []):
                    text = item.get(key, "") if isinstance(item, dict) else item
                    if not numerals(text):
                        fail(f"{rule['list']} is missing a number")
                        break
            elif op == "item_numbers_from":
                allowed = set(numerals(packet.get(rule["source"], "")))
                key = rule.get("key")
                for item in packet.get(rule["list"], []):
                    if key and isinstance(item, dict):
                        text = item.get(key, "")
                    else:
                        text = item if isinstance(item, str) else " ".join(str(value) for value in item.values())
                    if any(number not in allowed for number in numerals(text)):
                        fail(f"number in {rule['list']} is not in the source")
                        break
            else:
                raise ValueError(f"unknown rule {op}")
        except ValueError as exc:
            if str(exc).startswith("unknown rule"):
                raise
            fail(str(exc))
    return {"pass": not violations, "violations": violations}

RULES = [{'op': 'required', 'fields': ['records', 'anchor', 'fact', 'draft']},
 {'op': 'numbers_from', 'field': 'draft', 'source': 'records'},
 {'op': 'include_words', 'field': 'draft', 'source': 'anchor'},
 {'op': 'contains_field', 'field': 'draft', 'source': 'fact'},
 {'op': 'words', 'field': 'draft', 'max': 150},
 {'op': 'questions', 'field': 'draft', 'max': 1},
 {'op': 'banned',
  'field': 'draft',
  'phrases': ['statute',
              'punitive',
              'lawsuit',
              'illegal',
              'guaranteed',
              'attorney',
              'small claims']}]
RULE = "The item name and the order id are copied from the order."


def check(packet: dict) -> dict:
    if not isinstance(packet, dict):
        raise ValueError("expected a JSON object")
    result = run(packet, RULES)
    result["rule"] = RULE
    return result


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2 or argv[0] != "check":
        payload = {"pass": False, "violations": ["usage: check.py check <input.json>"]}
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 2
    path = Path(argv[1])
    try:
        packet = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        payload = {"pass": False, "violations": [f"could not read {path.name}: {exc}"]}
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 2
    if not isinstance(packet, dict):
        payload = {"pass": False, "violations": ["expected a JSON object"]}
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 2
    try:
        result = check(packet)
    except ValueError as exc:
        result = {"pass": False, "violations": [str(exc)]}
        json.dump(result, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 1
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
