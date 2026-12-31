# The packed runs of the series `m5e`

Each file is one run of InvVexAlign on one comparison, with all of its evidence and with the two checks that its verdict rests on. There are 89 of them, 59 MB together. The branch shares no history with the others, so that they stay small.

The ledger `parity/attempts/candidate/m5e.json` in the code has the SHA-256 of each file. `make parity-recheck` fetches this branch, compares the digests, and judges every run afresh. `parity/README.md` explains how.
