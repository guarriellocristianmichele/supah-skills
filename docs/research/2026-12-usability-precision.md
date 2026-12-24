# Judged precision of the usability rules

Measured 2026-12-24 for ADR 0029 and issue #115. The eleven rules of `skills/ai-slop-design/USABILITY.md` were run on public applications, and every finding was judged by a second reader. **Both readers were language models, not people**: one session of the model that ran the sample proposed, and fresh sessions of the same model judged. This note holds counts, names and addresses; no line of the sampled code is in it.

## Method

- **Pages.** 28 pages of 14 applications, each the project's own public demo or site, opened in a browser at 1440x900 and 390x844 and measured with the snippet of `MEASURE.md`. Where a demo asks for a sign-in, only the details it shows on its own page were used. The pages were read: opened, sorted, filtered, paged, left and entered again. No form that writes was sent, and no record was created, edited or deleted. A slow or a failed call was made in the browser alone, by holding or replacing the answer. No application was built or run on this machine.
- **Findings on pages.** The first reader wrote 64 findings, one per rule and surface, with the screenshots, the measures and the source lines, before any of them was judged.
- **Findings from the scanner.** `nested-cards` and `table-as-cards` also come from the scanner, so it was run on the source of 43 repositories (scan 1). The first reader read all 93 hits and named the 47 an audit would report; then the judge got all 93 without that list. The counts below hold the 47.
- **Judging.** A judge got the finding, the evidence and the rule's text, and neither the first reader's opinion nor the bar. A finding is real when its facts hold in the screenshot, the measures and the source, the rule matches and no keep reason holds; in doubt it is not real. One judge read the findings on pages, another scan 1.
- **Status.** A rule is `planned` once at least 8 findings were judged and at least 70% of them were real (ADR 0024). `tests/test_usability.py` compares the table with the `Status:` lines.
- **Left out.** The demos of Vendure, Bagisto, Krayin and Argo CD gave an error, those of Umami and Saleor were not found, the one of Kimai shows no sign-in on its page, and gitea.com asks for one. The clone of unkeyed/unkey failed. Four pages were opened and replaced by another of the same application before anything was written down, since they held no list worth measuring: the shopping lists of Mealie and the activities of Ghostfolio (empty), the lists of LinkAce (three) and the projects of Redmine.

## Precision

| rule | judged | real | precision | status |
|---|---|---|---|---|
| missing-pagination | 8 | 8 | 100% | planned |
| missing-sort | 14 | 13 | 93% | planned |
| table-as-cards | 19 | 16 | 84% | planned |
| heavy-filters | 2 | 2 | 100% | report-only |
| lost-state | 6 | 6 | 100% | report-only |
| flat-hierarchy | 4 | 3 | 75% | report-only |
| type-scale | 11 | 10 | 91% | planned |
| nested-cards | 32 | 19 | 59% | report-only |
| spacing | 1 | 1 | 100% | report-only |
| unclear-page | 7 | 5 | 71% | report-only |
| missing-state | 7 | 7 | 100% | report-only |

`nested-cards` is 0 of 2 on pages and 19 of 30 from the scanner, `table-as-cards` 2 of 2 and 14 of 17. The judge had called 26 of the 32 real; seven of them were fields once the rule was made clear, and count as not real (Limits).

## Scanner hits

A tier answers another question than a status: how often a hit is what its rule names, `kept` hits included, before anyone filters them (ADR 0011). Both rules stay at tier W.

| rule | judged | real | tier |
|---|---|---|---|
| nested-cards | 18 | 12 | W |
| table-as-cards | 16 | 11 | W |

The hits were judged three times, by a fresh judge each time (the table holds their verdicts as given), and the scanner was fixed in between for each kind of false positive that came back:

| sample | repositories | nested-cards: real of judged | table-as-cards: real of judged | fixed after it |
|---|---|---|---|---|
| scan 1 | 43 | 33 of 38 | 16 of 55 | plans with a price; tiles of a label and a value; icons and plural endings counted as values; long text; a card around a table or a list; a radio button in the card; the phone layout under `hidden max-md:block`; a box around one text |
| scan 2 | 20 others | 21 of 33 | 14 of 28 | a box around one field and its label; a notice that opens with its icon; two more forms of a list written in the file |
| scan 3 | 14 others, and 3 new hits from the first two | 12 of 20 | 11 of 17 | a picture of a page (`aria-hidden`); the word `card` in a string that code compares with |

The tiers rest on scan 3, less the three hits its fixes removed, since the scanner had been fixed on the first two. Counting every judged hit that the scanner still prints would give `nested-cards` 59 of 70 (84%), which is tier M, and `table-as-cards` 41 of 75 (55%). That figure flatters `nested-cards`: scanned for the first time, the later repositories gave 21 of 33 and 12 of 20. No hit judged a defect of `table-as-cards` was lost to a fix; `nested-cards` lost seven, all a switch with its label in a box, which the rule now calls a field (Limits). The false positives are named above `PRECISION` in `scripts/calibrate_design.py`.

**After the review of #108.** Both rules were widened: a box that shows a record next to a switch, a component named like a notice (`<CustomerInfo />`), a link whose values each have an element of their own, and a record with a `plan`, a `label` or a `value` among its fields are now read. The scanner before and after was run on the frontend files of the same 77 repositories at the same commits. Before the change it printed 145 hits, all judged above; the widened scanner printed the same 145 and one more, in `table-as-cards` (Dokploy/dokploy, `server-list.tsx:68`). A fresh session of the model judged that one, without the opinion of the session that changed the scanner: not real, the entries of a side navigation. A link inside a `<nav>` was then left out again, and the scan printed the 145. The tables stay as they were; with that hit counted, `table-as-cards` would be 11 of 17 (65%). So these repositories show that the wider reading adds no false positives there, and say nothing about how precise it is where it does find something.

## Counts

| repository | rule | judged | real |
|---|---|---|---|
| bagisto/bagisto | table-as-cards | 1 | 0 |
| BookStackApp/BookStack | lost-state | 1 | 1 |
| BookStackApp/BookStack | type-scale | 2 | 2 |
| BookStackApp/BookStack | nested-cards | 1 | 0 |
| chatwoot/chatwoot | table-as-cards | 1 | 1 |
| chatwoot/chatwoot | nested-cards | 1 | 1 |
| coollabsio/coolify | table-as-cards | 3 | 3 |
| documenso/documenso | table-as-cards | 2 | 1 |
| documenso/documenso | nested-cards | 1 | 1 |
| Dokploy/dokploy | table-as-cards | 2 | 2 |
| Dokploy/dokploy | nested-cards | 5 | 1 |
| filamentphp/demo | missing-sort | 2 | 2 |
| firefly-iii/firefly-iii | missing-sort | 1 | 1 |
| firefly-iii/firefly-iii | flat-hierarchy | 1 | 0 |
| firefly-iii/firefly-iii | type-scale | 2 | 2 |
| formbricks/formbricks | table-as-cards | 1 | 1 |
| ghostfolio/ghostfolio | lost-state | 1 | 1 |
| ghostfolio/ghostfolio | type-scale | 1 | 0 |
| ghostfolio/ghostfolio | nested-cards | 1 | 1 |
| ghostfolio/ghostfolio | unclear-page | 2 | 2 |
| go-gitea/gitea | missing-pagination | 2 | 2 |
| go-gitea/gitea | missing-sort | 2 | 2 |
| go-gitea/gitea | heavy-filters | 1 | 1 |
| grokability/snipe-it | missing-sort | 2 | 2 |
| grokability/snipe-it | flat-hierarchy | 2 | 2 |
| grokability/snipe-it | type-scale | 2 | 2 |
| grokability/snipe-it | unclear-page | 2 | 2 |
| immich-app/immich | nested-cards | 1 | 0 |
| karakeep-app/karakeep | missing-pagination | 2 | 2 |
| karakeep-app/karakeep | missing-sort | 1 | 1 |
| karakeep-app/karakeep | table-as-cards | 1 | 1 |
| karakeep-app/karakeep | lost-state | 1 | 1 |
| karakeep-app/karakeep | nested-cards | 3 | 1 |
| karakeep-app/karakeep | unclear-page | 1 | 0 |
| karakeep-app/karakeep | missing-state | 1 | 1 |
| Kovah/LinkAce | missing-pagination | 2 | 2 |
| Kovah/LinkAce | missing-sort | 2 | 2 |
| krayin/laravel-crm | nested-cards | 1 | 1 |
| langfuse/langfuse | table-as-cards | 1 | 1 |
| langfuse/langfuse | nested-cards | 8 | 6 |
| linkwarden/linkwarden | missing-pagination | 1 | 1 |
| linkwarden/linkwarden | missing-sort | 2 | 2 |
| linkwarden/linkwarden | table-as-cards | 1 | 1 |
| linkwarden/linkwarden | lost-state | 2 | 2 |
| linkwarden/linkwarden | missing-state | 2 | 2 |
| marmelab/atomic-crm | table-as-cards | 1 | 1 |
| marmelab/react-admin | nested-cards | 1 | 0 |
| mealie-recipes/mealie | missing-pagination | 1 | 1 |
| mealie-recipes/mealie | missing-sort | 1 | 0 |
| mealie-recipes/mealie | lost-state | 1 | 1 |
| mealie-recipes/mealie | flat-hierarchy | 1 | 1 |
| mealie-recipes/mealie | type-scale | 2 | 2 |
| mealie-recipes/mealie | unclear-page | 1 | 1 |
| mealie-recipes/mealie | missing-state | 2 | 2 |
| novuhq/novu | nested-cards | 2 | 0 |
| redmine/redmine | type-scale | 2 | 2 |
| relaticle/relaticle | table-as-cards | 1 | 1 |
| relaticle/relaticle | nested-cards | 1 | 1 |
| sysadminsmedia/homebox | missing-sort | 1 | 1 |
| sysadminsmedia/homebox | heavy-filters | 1 | 1 |
| sysadminsmedia/homebox | spacing | 1 | 1 |
| sysadminsmedia/homebox | unclear-page | 1 | 0 |
| sysadminsmedia/homebox | missing-state | 2 | 2 |
| triggerdotdev/trigger.dev | table-as-cards | 1 | 1 |
| vendure-ecommerce/vendure | table-as-cards | 2 | 1 |
| windmill-labs/windmill | table-as-cards | 1 | 1 |
| windmill-labs/windmill | nested-cards | 6 | 6 |

## Hand-run audit

The audit of `AUDIT.md` was run by hand on the two test pages, `bad-page.tsx` and `good-page.tsx` of `tests/fixtures/design/cards/`, by a fresh session that was told neither the expected result nor the files' names: they stood as two routes of a small project. No browser was used, so what needs a page was `not judged`.

| page | defects | the other answers |
|---|---|---|
| bad | `table-as-cards`, `missing-sort`, `missing-pagination`, `nested-cards`, and `missing-state` | 2 `n/a`, 4 `not judged` |
| good | `missing-sort` | 3 `pass`, 1 `n/a`, 6 `not judged` |

- The four defects expected on the bad page were found, the two scanner hits among them. The fifth is there too: the page shows nothing for a failed call or an empty list.
- The good page was expected to have no finding and got one. Its table sorts from its headers; the list that replaces the table on a phone has no sort control and states no order. The auditor called it the most debatable of its findings. The page was left as it is, so that the result stands as it came out.
- The auditor also asked how to answer a rule that one width meets and another breaks. The rules did not say; they now make it a `defect` whose evidence names the width, as the auditor had answered.

## What the sample showed

- `missing-pagination`: all eight split the list and state no total. Four of them (LinkAce, Gitea) number their pages and mark the current one. The judge read "total" as the number of records, and the rule now says so; read as the number of pages, those four would not be real and the rule would be report-only.
- `missing-sort`: twelve of the thirteen real findings are lists that can be ordered and do not say in which order they stand, mostly because it shows only inside a closed menu, or because the default order marks no header. One is a table nobody can order. The miss was a button whose icon does show the direction.
- `type-scale`: the ten real findings are pages with sizes too close to tell apart, most of them a pixel or less (13, 12.6 and 12). The miss counted a size that only the demo's banner has.
- `table-as-cards` in a reader's hands was right in 16 of 19, where the scanner alone is right in little more than half. What it cannot see is why the cards are there: a choice among a few, a feed to read, results made once and not kept, a table on a wider screen in another file.
- `nested-cards` was right in 19 of 32, below the bar. Seven of the misses are a switch with its label in a box, and both misses on pages were cards one opens, a keep reason. The scanner's remaining false positives are mostly notices without an icon the rule knows, and boxes that stand in for one field.
- `lost-state` (6 of 6) and `missing-state` (7 of 7) had no miss and too few findings; they stay report-only until more are judged.

## Pages

- marmelab/react-admin: <https://marmelab.com/react-admin-demo/#/orders>, <https://marmelab.com/react-admin-demo/#/reviews>
- marmelab/atomic-crm: <https://marmelab.com/atomic-crm-demo/#/contacts>, <https://marmelab.com/atomic-crm-demo/#/companies>
- grokability/snipe-it: <https://demo.snipeitapp.com/hardware>, <https://demo.snipeitapp.com/users>
- filamentphp/demo: <https://demo.filamentphp.com/shop/orders>, <https://demo.filamentphp.com/projects>
- firefly-iii/firefly-iii: <https://demo.firefly-iii.org/transactions/withdrawal>, <https://demo.firefly-iii.org/accounts/asset>
- mealie-recipes/mealie: <https://demo.mealie.io/g/home>, <https://demo.mealie.io/g/home/recipes/categories>
- karakeep-app/karakeep: <https://try.karakeep.com/dashboard/bookmarks>, <https://try.karakeep.com/dashboard/tags>
- linkwarden/linkwarden: <https://demo.linkwarden.app/links>, <https://demo.linkwarden.app/collections>
- sysadminsmedia/homebox: <https://demo.homebox.software/search>, <https://demo.homebox.software/locations>
- ghostfolio/ghostfolio: <https://ghostfol.io/en/home/holdings>, <https://ghostfol.io/en/accounts>
- Kovah/LinkAce: <https://demo.linkace.org/guest/links>, <https://demo.linkace.org/guest/tags>
- redmine/redmine: <https://www.redmine.org/projects/redmine/issues>, <https://www.redmine.org/issues/44831>
- go-gitea/gitea: <https://demo.gitea.com/explore/repos>, <https://demo.gitea.com/explore/users>
- BookStackApp/BookStack: <https://demo.bookstackapp.com/books>, <https://demo.bookstackapp.com/search?term=book>

## Repositories

The demos follow their projects, so a page may run a slightly different version than the commit its source was read at.

| repository | commit | used for |
|---|---|---|
| actualbudget/actual | `0b6656b02af50e52f31e2c7aae8e30463fb23368` | scan 2 |
| akaunting/akaunting | `3ca1adde3374ab1c761eba3ea5e4c57d762184ab` | scan 2 |
| anonaddy/anonaddy | `5ef3320ee03fb7b03b73855b2eeb3c631e0d9ab0` | scan 3 |
| appwrite/console | `843f17e6e0ebe1f6c6ef01efa1ec96ae9bb2f85c` | scan 3 |
| argoproj/argo-cd | `d79cc7ed3b6f823db6c3b50c47bbc66a20c3d017` | scan 1 |
| bagisto/bagisto | `0b3320997af368f42dd2e484baa024f3e0bac193` | scan 1 |
| baptisteArno/typebot.io | `921c865a738e369950b055d8f2d20af07159b960` | scan 2 |
| BookStackApp/BookStack | `173fd868bc41f676d291984c444b8acca4537c36` | pages, scan 1 |
| cachethq/cachet | `9de56b67a50e50314bf0d49ed0d3c260380fcfa9` | scan 2 |
| calcom/cal.com | `ae027bb70e694e2d2c44569f398d6cbcee0389b1` | scan 3 |
| CapSoftware/Cap | `647184ad3af0d5b72654919869c59cfb705c961d` | scan 3 |
| chatwoot/chatwoot | `be0edf5b330654f1ecbd9354f9a307a9e223398d` | scan 1 |
| coollabsio/coolify | `28de2d2097845284b28138e28c0683b8d73a10cb` | scan 1 |
| directus/directus | `7ef25318fc81c6d713b03e8ba2cc78ee1989facf` | scan 2 |
| documenso/documenso | `1af80278910157ec04783552cfeafd2ce017fbad` | scan 1 |
| Dokploy/dokploy | `13b2c140773930ca3a87cdb3af4fada36b71b2a6` | scan 1 |
| dubinc/dub | `d491d094ff6d0285916338ce9df27a21690df4e8` | scan 3 |
| elie222/inbox-zero | `3a4cfc4a168c37b55a80044633e4ac0eddc465ba` | scan 3 |
| filamentphp/demo | `0ae999b6d0c4244d8299c1e5d4ff447a1398e4f7` | pages, scan 1 |
| firefly-iii/firefly-iii | `ce95ac21606987b72b89e51ad7649ebb400369e4` | pages, scan 1 |
| FlowiseAI/Flowise | `9291856d1ea4a4ceea9f8fef8ce14f4f6c81e8eb` | scan 2 |
| formbricks/formbricks | `ea9db7012062a64ee3107806df1f0dc2c49a4868` | scan 1 |
| gethomepage/homepage | `34a4a95a553578912f523aa4293e02784f41c194` | scan 1 |
| ghostfolio/ghostfolio | `59390dc21be3d4b5efc901dff630c64cfe9faf67` | pages, scan 1 |
| gitroomhq/postiz-app | `326cae9e8efc97794a8d75a42301b92425e0de50` | scan 2 |
| go-gitea/gitea | `56fa68f3eaa4b9e75dfd71173afec11ec5705744` | pages, scan 1 |
| grokability/snipe-it | `4e27ccee2afe3e5176ac801b5f4a07dd652be011` | pages, scan 1 |
| hatchet-dev/hatchet | `a73c76f369d0a284a96444c5270a3ff06459bd92` | scan 1 |
| hoppscotch/hoppscotch | `f690151d3f262c97305f87ddf141c6c39699b21e` | scan 2 |
| immich-app/immich | `a88c60d46e8140536407656fd89468d0e66c9266` | scan 1 |
| Infisical/infisical | `063d82619da70025bb0c2d9f65a488d22d7d889a` | scan 2 |
| invoiceninja/invoiceninja | `40a67c46068791a36990b208e1f189a3cf83e392` | scan 2 |
| karakeep-app/karakeep | `8be59b31c01e4e8d396266940daf6dd8899a5e33` | pages, scan 1 |
| kimai/kimai | `404369fcb5d32d06639fa7e3b90aff6017b510db` | scan 1 |
| koel/koel | `4f8753e1329a7212d022bff0b07560a569d90976` | scan 1 |
| Kovah/LinkAce | `fbd500fb3f6caaab0142e5cb74a87deaa4aefe02` | pages, scan 1 |
| krayin/laravel-crm | `d8f56150214ac5f89f3f6f5fc10e9254e84ec567` | scan 1 |
| langfuse/langfuse | `6e96cfb3bb70f01f0e02550ae960cca9917d9f4b` | scan 1 |
| langgenius/dify | `db3578ab2be2834525cba5498815781be9847e81` | scan 3 |
| laravelio/laravel.io | `cb857dee86b2ff107509fe8808121b1fad4b2504` | scan 1 |
| leantime/leantime | `e1bccec64ee653abea3ab8a18c322e2e37913df9` | scan 2 |
| lightdash/lightdash | `ffd0f8b137ca88b51e63be18fb3fdae6f05bde63` | scan 2 |
| linkwarden/linkwarden | `30a73ead9b24553133943d4c394d2480753932d5` | pages, scan 1 |
| logto-io/logto | `5a6ad481a28857e5c1d4e1f80706a7f3be31a4a8` | scan 3 |
| louislam/uptime-kuma | `90ad84f78c9f4ae9a00b0dc38cc90496694e6b73` | scan 2 |
| lukevella/rallly | `1ee7bb74412177270063285f00215f7324d20db8` | scan 3 |
| makeplane/plane | `b0a1b96d1b57734c376e641d460fefc8bd18f4a2` | scan 2 |
| marmelab/atomic-crm | `7ebab3fdc99f6af907fe228bc5b0f28471747b18` | pages, scan 1 |
| marmelab/react-admin | `c197790410ba36ca98335babdf8faf436c66b67a` | pages, scan 1 |
| mealie-recipes/mealie | `46fc3cd632f25de6a75d48affe7f333137479dbe` | pages, scan 1 |
| medusajs/medusa | `db9f90550d738a416c9eb18828b09fce186506d5` | scan 1 |
| mfts/papermark | `ed19717ec02a1ac79aecf5569159aa9d2d869312` | scan 2 |
| midday-ai/midday | `51587319f26a0ffaa9dfccab1920373cb65689b7` | scan 1 |
| Mintplex-Labs/anything-llm | `0e277cd080886319dd0558b1a11e3a75bd582615` | scan 3 |
| monicahq/monica | `6dae63673a659798a4ae629a454e9074a4c1d311` | scan 1 |
| nocodb/nocodb | `bdf95372eccb04f77fcba61dc44765f5aa53dec2` | scan 2 |
| novuhq/novu | `6f8cfa329e203a01253f8516c2d5543d82fa1056` | scan 1 |
| open-webui/open-webui | `8f8ff29b4c6e869049ccc915b2d73ab5ff3f03d4` | scan 1 |
| openpanel-dev/openpanel | `a8ac25a95beb2a8deab1e5c083ab0a081329d8df` | scan 3 |
| openstatusHQ/openstatus | `705729fb6278f25c3e3d457abef384975a259e70` | scan 1 |
| pocket-id/pocket-id | `02e323f326dca6a0a1338f6239571f792e2442e5` | scan 3 |
| pocketbase/pocketbase | `7f2773ec234b62d0b80ca47c508397cb3d0da3ea` | scan 2 |
| pterodactyl/panel | `b75bb8801781ba9264b097ddc36a43dcde378e90` | scan 2 |
| redmine/redmine | `71482a889ea6c7a120fd13b9c53026e156927c2e` | pages, scan 1 |
| relaticle/relaticle | `febdda2b5379e0c8b8a54f51fad0f67224f14467` | scan 1 |
| rybbit-io/rybbit | `17844aae6586c70630b0f499bb3b057c8b475fa0` | scan 2 |
| saleor/saleor-dashboard | `8c99bf172c21abf86785fa2b9e5829d0deef21ba` | scan 1 |
| satnaing/shadcn-admin | `de00d9aecf83d50a2aba9770fdf25c4811b39281` | scan 1 |
| solidtime-io/solidtime | `b4ee40a3c727c8a2da05e9f06ead62c4ac3aeeba` | scan 3 |
| Sylius/Sylius | `f7e0884f1bb149ea4e3a84097ec377acbb4bad22` | scan 1 |
| sysadminsmedia/homebox | `1c4bda3d116527049f8a478139c9379dc757d11e` | pages, scan 1 |
| triggerdotdev/trigger.dev | `33ff850594f22d5bb0303c45cc9a5be500c6e039` | scan 1 |
| twentyhq/twenty | `e77299d020410adcc756faaf99911b596dfdc0ee` | scan 2 |
| umami-software/umami | `71b7be542490e6b7b342e4cf6873af592fbc1833` | scan 1 |
| usememos/memos | `9e197910e3220245b5cce73e0a4aefae22cdff84` | scan 3 |
| vendure-ecommerce/vendure | `a403fc735b18bb71bc89f251888fca0b98e98b55` | scan 1 |
| windmill-labs/windmill | `a3cd57171b6daa99858796c617334cc02ef65947` | scan 1 |

## Limits

- Models judged, and the judges come from the same model as the reader who proposed. A person has not read the verdicts.
- Seven verdicts of `nested-cards` were changed after the judging, without judging anything again. The rule did not say whether a switch with its label in a box is a field or a card: the first judge called seven such boxes cards, the second called three boxes around one checkbox fields. With the seven as real the count was 26 of 32 (81%), enough for `planned`. The rule now says that a box holding one control and its label is a field, as the scanner already reads it, so the seven count as not real.
- Several findings come from one application, and from one component used on two pages: the 14 of `missing-sort` are from 9 applications, the 11 of `type-scale` from 6. In scan 2, eight hits of `nested-cards` are one pattern in one file of Leantime, and in scan 3 five are from one page of Inbox Zero.
- The demos hold little data. Karakeep had 7 bookmarks and Linkwarden 8 collections, and a finding there rests on what the source shows.
- The applications are open-source and maintained. Pages made quickly by a model may give another precision.
