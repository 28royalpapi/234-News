# 234 News — Nigerian Voice and Pronunciation Acceptance

This benchmark is for selecting and approving the three presenter voices and any future Yoruba, Igbo, Hausa or Pidgin engine. It is an editorial QA specification, not a pre-approved dictionary.

## Required benchmark sets

Each candidate engine must be tested on:

- At least 100 Nigerian English names, locations, ministries, regulators, agencies, institutions and company names.
- At least 50 Yoruba, 50 Igbo and 50 Hausa phrases/names per language before that language can be advertised as supported.
- At least 30 numbers, dates, percentages, currency figures, decimals, abbreviations and acronyms.
- At least 20 code-switching examples (English mixed with a Nigerian language) for any engine claiming that capability.
- Short headline reads, 30–60 second scripts, long-form narration and rapid breaking-news inserts.

## Starter test list

The following English newsroom proper nouns are prompts only. Editorial reviewers should add an authoritative phonetic reading or a locally recorded reference before scoring:

Lagos; Abuja; Ibadan; Abeokuta; Ado-Ekiti; Akure; Awka; Abakaliki; Enugu; Nsukka; Onitsha; Ogbomoso; Ilorin; Osogbo; Ijebu-Ode; Uyo; Calabar; Yenagoa; Port Harcourt; Owerri; Makurdi; Lokoja; Minna; Lafia; Jalingo; Yola; Maiduguri; Damaturu; Dutse; Gusau; Sokoto; Birnin Kebbi; Katsina; Kano; Zaria; Kaduna; Jos; Bauchi; Gombe; Umuahia; Ikot Ekpene; Sapele; Warri; Ado; Owo; Ilesa; Okitipupa; Ikom; Eket; Biu.

Names to include in the benchmark should be drawn from the newsroom's current stories and verified by a pronunciation editor. Do not hard-code a model's guess as authoritative pronunciation.

## Scoring

Score each take from 1–5 on:

1. Segmental accuracy (consonants, vowels and syllable clarity).
2. Tone and lexical stress where the language requires it.
3. Correct word boundaries and natural connected speech.
4. Nigerian accent authenticity without caricature.
5. Rhythm, pacing, emphasis and intelligibility.
6. Proper-noun accuracy.
7. Number, currency and acronym reading.
8. Consistency across repetitions and long-form segments.

For each language, collect at least two independent fluent/native-speaker reviews. A failed item must be recorded with the exact text, intended reading, engine output, reviewer note and corrected form; do not silently normalise the script.

## Pass criteria before broadcast use

- No critical name, location, agency or amount misread in the broadcast script set.
- At least 95% of benchmark tokens receive a score of 4 or 5 from the reviewers.
- Both reviewers rate intelligibility at least 4/5.
- No systematic tone error on the language-specific tests.
- Stable voice identity and no obvious audio artifacts across a five-minute continuous read.
- Presenter voice rights and model training-data rights are documented.

A model card's language tag, a demo clip or a high-quality English sample is not acceptance evidence for another language.
