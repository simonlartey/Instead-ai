# 9. Save the meaning of a sentence, and search it without an index

**Status:** Accepted, December 2026

## Problem
Two people can want the same thing and use no common word: "ramen at 1 am" and "warm food after midnight". The fixed categories are too wide to show that. To group such sentences, their meaning has to be saved in a form that can be compared.

## Decision
**A vector for each sentence.** The container that reads the sentences already turns each one into 384 numbers with all-MiniLM-L6-v2, to find its category. It now saves these numbers in `need_vectors`, in the same transaction as the reading. No other model or service is needed.

**In PostgreSQL, with pgvector.** The extension is in the database image already. So the vectors have the same transactions, backups and deletion rules as everything else, and there is no second database to keep in step. The column type is a few lines in `app/needs/vector_type.py`, so the web app gets no new dependency.

**The method is saved with it.** Vectors of two models can't be compared, so a search uses one method only. With another `VECTOR_METHOD`, the container makes all of them again.

**Deleted with the sentence.** Words can partly be guessed from a vector, so it is treated like the text. It exists only for invented areas, the database enforces that through the sentence, and it goes when the event goes.

## An index or not
`python -m evaluation.vector_search` compares the exact search with an HNSW index. It repeats 158 real sentences with random changes, and shows the median of 30 searches for the 10 closest, in a container on a 2017 laptop. The times will differ on another computer:

| Sentences | Exact | HNSW index | Same results | Size of the index | Time to make it |
|---|---|---|---|---|---|
| 1,000 | 3.3 ms | 2.9 ms | 100% | 2 MB | under 1 s |
| 5,000 | 7.1 ms | 3.4 ms | 100% | 10 MB | 3 s |
| 20,000 | 30.6 ms | 12.3 ms | 100% | 41 MB | 13 s |
| 100,000 | 90.9 ms | 6.0 ms | 96% | 205 MB | 270 s |

**There is no index now.** The largest set today, the `demo` towns, has 1,634 sentences in the database. Events are deleted within 30 days, so the number stays bounded. The exact search never misses a sentence and costs nothing when one is saved.

**An index pays off from about 20,000 sentences in one area,** if a person waits for the answer. For a job that runs once a day, even 100,000 are no problem. An index has a cost that this table does not show: it finds the closest sentences of all areas first and only then leaves out the other areas, so it can return too few. It would need one index for each area, or pgvector's iterative scans.

## The extension
The migration adds pgvector like PostGIS in [ADR 7](0007-catalog.md): the databases from `infra/` need nothing else. If the role may not add it, the migration stops, says what to do and changes nothing. Going back removes the table and leaves the extension.

## Consequences
- After the migration, `flask needs set-up-role` has to run again before the new container starts, because the reader's role needs the right to write the new table.
- The new container reads all sentences once more to add their vectors. For the `demo` towns this takes about 15 seconds.
- Similar numbers don't always mean the same wish. Two sentences with the same price can be closer than two about the same dish. How well groups work is measured separately.
