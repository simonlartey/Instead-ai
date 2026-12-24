# How the system is tested with invented data

`simulation/` makes two invented towns, Quillbrook and Fennimoor, with shops, people and demand. Later parts look for gaps between what people want and what the shops offer.

We decide ourselves what people want and which shops exist, so a good result here proves nothing about a real town.

## Making the towns

```bash
python -m simulation make --profile demo --seed 1
```

| Profile | Events | People | Shops |
|---|---|---|---|
| `tiny`, for every test run | 161 | 26 | 7 |
| `demo` | 5,040 | 698 | 28 |
| `bench` | 42,000 | 5,770 | 70 |

These are for seed 1. Even `bench` takes only seconds. The same seed, profile and version give the same files, byte for byte. This was compared on macOS and Linux, both with Intel processors. A manifest holds the seed, the profile, the version, the counts and a checksum, and a test compares the checksum of `tiny`.

## What happens in them

- **Late meals:** in Quillbrook the affordable kitchen closes at 10 PM, and the late one costs too much. In Fennimoor an affordable one never closes. More people want it on Friday and Saturday.
- **Enough:** many people in Quillbrook want coffee or a quiet place to study, and both exist.

People search, ask for something, or say whether they found it. Everything is chosen from the same fixed lists as in the app.
