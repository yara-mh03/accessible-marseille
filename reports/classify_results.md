# Need-type classification (Week 4 comparison)

30 requests (10 per label). Keyword rules were written from the dev split only; the test split was run once, with every setting frozen. LLM run on test only.

| split   | method    |   accuracy |   n |   seconds_per_request |   tokens_in |   tokens_out |
|:--------|:----------|-----------:|----:|----------------------:|------------:|-------------:|
| dev     | keywords  |      1     |  15 |                 0     |           0 |            0 |
| test    | keywords  |      0.533 |  15 |                 0     |           0 |            0 |
| dev     | zero-shot |      0.733 |  15 |                 0.035 |           0 |            0 |
| test    | zero-shot |      0.4   |  15 |                 0.034 |           0 |            0 |
| test    | llm       |      1     |  15 |                 3.621 |         835 |          150 |

## Test errors

| method    | id   | label    | pred     | text                                                                            |
|:----------|:-----|:---------|:---------|:--------------------------------------------------------------------------------|
| keywords  | C21  | visual   | mobility | Je ne vois presque plus rien depuis mon glaucome                                |
| keywords  | C22  | visual   | mobility | Mon ami se déplace avec une canne blanche                                       |
| keywords  | C24  | visual   | mobility | J'ai une DMLA et je ne distingue plus les visages                               |
| keywords  | C25  | visual   | mobility | Il me faut des grands caractères et un bon éclairage pour lire                  |
| keywords  | C26  | hearing  | mobility | Je porte des appareils auditifs et le bruit me gêne beaucoup                    |
| keywords  | C28  | hearing  | mobility | I am hard of hearing and need written information at the desk                   |
| keywords  | C30  | hearing  | mobility | Les annonces sonores ne servent à rien pour moi : il me faut un affichage écrit |
| zero-shot | C16  | mobility | visual   | Ma mère ne peut plus faire plus de cent mètres à pied                           |
| zero-shot | C18  | mobility | hearing  | Après mon AVC je me déplace avec un déambulateur                                |
| zero-shot | C23  | visual   | mobility | I am blind and would like tactile exhibits                                      |
| zero-shot | C25  | visual   | mobility | Il me faut des grands caractères et un bon éclairage pour lire                  |
| zero-shot | C26  | hearing  | visual   | Je porte des appareils auditifs et le bruit me gêne beaucoup                    |
| zero-shot | C27  | hearing  | visual   | Ma fille est née sourde et ne parle pas                                         |
| zero-shot | C28  | hearing  | mobility | I am hard of hearing and need written information at the desk                   |
| zero-shot | C29  | hearing  | visual   | Je n'entends rien sans mon implant cochléaire                                   |
| zero-shot | C30  | hearing  | visual   | Les annonces sonores ne servent à rien pour moi : il me faut un affichage écrit |