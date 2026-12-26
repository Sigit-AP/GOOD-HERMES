# Meme Generation Examples

Run these commands from the skill directory. Each writes `meme.png` to
the current directory; choose another output name to keep an earlier result.

## Example 1: Debugging at 2 AM

**Topic:** debugging production at 2 AM
**Template:** this-is-fine

```bash
python scripts/generate_meme.py this-is-fine ./meme.png "PRODUCTION IS DOWN" "This is fine"
```

## Example 2: Developer Priorities

**Topic:** choosing between writing tests and shipping features
**Template:** drake

```bash
python scripts/generate_meme.py drake ./meme.png "Writing unit tests" "Shipping straight to prod"
```

## Example 3: Exam Stress

**Topic:** final exam preparation
**Template:** two-buttons

```bash
python scripts/generate_meme.py two-buttons ./meme.png "Study everything" "Sleep" "Me at midnight"
```

## Example 4: Escalating Solutions

**Topic:** fixing a CSS bug
**Template:** expanding-brain

```bash
python scripts/generate_meme.py expanding-brain ./meme.png "Reading the docs" "Stack Overflow" "!important on everything" "Deleting the stylesheet"
```

## Example 5: Hot Take

**Topic:** tabs vs spaces
**Template:** change-my-mind

```bash
python scripts/generate_meme.py change-my-mind ./meme.png "Tabs are just thicc spaces"
```
