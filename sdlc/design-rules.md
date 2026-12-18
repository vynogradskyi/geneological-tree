# Family Tree Design Rules

Last updated: 16.12.2026.

## Purpose and scope

This file is mandatory for all agents that design, implement or check the project's interface: the tree, cards, menu, search, photo viewing, forms and responsive states. Before such changes, also read [rules.md](rules.md), [sdlc.md](sdlc.md) and the sections of [deploy.md](deploy.md) that relate to the task.

The document records the general rules, the target mobile design behaviour from the prepared backlog story, and the separation of family branches set by the user. It does not claim that this design has already been implemented or published. The current implementation status is kept in `sdlc.md`; a documentation change on its own is not a command to implement or publish the interface.

A later explicit instruction from the user takes priority. Restrictions on data, photos, access and publication are defined by `rules.md`. When agreements change, update this file and the matching status in `sdlc.md`. Do not create contradicting copies of the design rules in other documents.

When preparing stories and bugs in [backlog.md](backlog.md), refer to specific sections of this file. Put an agreed new general requirement here; leave an unagreed option as a proposal in the task. Distinguish a defect against a rule in force from a request for new behaviour. Changing a rule does not by itself mean the interface already complies with it: record the implementation and verification separately in the task and in `sdlc.md`.

## Core principles

- The main content is people, photographs and the links between relatives. Controls must help to look at the tree and take up the minimum of permanent space.
- The main scenario: open the tree → choose a person → view details or a photo → go to a relative → return to the tree without losing the position.
- Search is a secondary feature. In the mobile version it does not take space on the main screen.
- Reveal additional actions as needed. The legend and project information must not turn into permanent panels above the tree.
- Keep the existing calm family style. Do not add decorative panels, metrics, advertising blocks or animations that distract from the tree.
- Distinguish viewing, personal layout settings and editing of family information. The appearance and captions must make clear what exactly will change and where the result is saved.
- Carry out a design task within its agreed scope. A mobile rework must not change the desktop behaviour or the order of other project tasks on its own initiative.

## Mobile composition

| Element | Target behaviour |
|---|---|
| Header | Height 56 CSS px, not counting the top safe area; a short title «Drzewo rodzinne» and a menu button. The context of the main person is allowed as a second compact line inside this height. |
| Main area | The tree fills the available area under the header. Do not add an outer page scroll for the sake of permanent control panels. |
| Initial view | The main person and their parents are visible at a readable scale, if these links are present in the data. Do not try to fit all generations at once at the cost of unreadable cards. |
| Quick actions | At the bottom over the tree: return to the main person and an overview of the whole tree. The captions are currently in Polish: «Joanna» and «Całe drzewo»; take the name from the data. |
| Zoom | A two-finger gesture and the available +/− buttons. The zoom percentage does not need a separate permanent panel. |
| Menu | Search, PDF, legend, the full project name, author, statistics and the view-mode status; language and sign-in/sign-out (the header action block of the desktop moves into the menu). In the "family" mode the first item is the "Tree / Family stories" switch (approved 07.12.2026, EPIC-001); a guest does not have this item. |
| Person details | A bottom panel that can be expanded to full screen. |

- Use the available dynamic screen height, taking browser bars and the safe area into account. The bottom buttons must not fall under the system gesture indicator.
- Do not hide the selected card or important actions under floating buttons; when centring, account for the area they occupy.
- Support widths from 320 CSS px and both orientations. In a low landscape window the details panel may take the whole screen at once if that keeps the content accessible.
- On a regular mobile screen do not show permanent read-only status lines or mouse instructions.
- Google sign-in exists on the site since STORY-027 (done 06.12.2026): the «Zaloguj się» button and, after sign-in, the email and «Wyloguj się» are in the header action block on desktop and in the menu on mobile; a signed-in user sees the mode label «Dane z bazy» — in the desktop header and next to the title in the mobile header, without increasing its height. A guest sees only the sign-in button; Firebase is not loaded until it is pressed. The language is switched through the menu, without increasing the mobile header.

## Navigation, search and gestures

- Dragging with one finger moves the tree; a two-finger gesture changes the scale. Gestures over the tree must not interfere with scrolling of an open details panel or menu.
- A short tap on a card opens the details. Finishing a drag must not accidentally open a card.
- Rearranging cards on mobile devices is off by default. The user turns it on explicitly in the layout settings; the active mode must be noticeable and the way out of it clear.
- Cards are not moved by hand (the feature was removed on 27.11.2026): dragging over a card moves the tree in the same way as over the background.
- The layout remains a personal browser setting and does not change family links or the main family JSON.
- Returning to the main person centres them at a readable scale. The overview of the whole tree fits the entire graph into the available area.
- Search opens from the menu item «Znajdź osobę». A separate magnifier in the mobile header is not needed.
- When search opens, focus moves to the input field. Account for the on-screen keyboard: the field, the results and the close action remain accessible.
- A result contains enough information to tell people with the same name apart. Use only existing information; for an empty result show a clear message.
- After a result is chosen, close the search and show and highlight the person in the tree. If the details open, provide an explicit transition «Pokaż w drzewie».
- Returning from the menu, search, a photo or a card keeps the position of the tree, except for an explicit choice of a new centre or the overview command.
- Mobile hints describe touches. Show them briefly when necessary; do not leave a permanent mouse instruction over the tree.

## Highlighting direct ancestors and descendants

The user's requirement of 27.11.2026, STORY-017 in the [backlog](backlog.md). This is target behaviour; implementation and verification have not been done in this statement of the task.

- Choosing a person highlights them, all available direct ancestors and all descendants, and the corresponding parent→child lines across all known generations. The set is determined by confirmed parent links and permanent IDs.
- The ascending and descending lines are traversed separately from the chosen person. Do not add side relatives through descent from their ancestors; spouses and sibling links do not by themselves widen the set. A person who is both a direct ancestor/descendant through another chain is included through that chain.
- The selected card stands out more strongly than the others. The accent of relatives and lines complements the frame, thickness and contrast, preserving the colours of the family branches, the photographs, the visibility and the readability of the rest of the tree. The highlight does not depend on colour alone and does not replace keyboard focus.
- Selection in the tree, in search and in navigation between relatives uses one current ID; changing the selection replaces the accents, and an explicit deselection returns the normal view. Mouse, keyboard and touch give the same result.
- The highlight does not change the main person, the data, the generations or the scale; it does not rebuild the tree and does not compact the children next to the chosen person. When the language or sizes change, keep the accents tied to IDs; after active parent links change, recompute the set.
- Do not carry the temporary highlight into the PDF or the print set automatically. Verify the user's example against the current data, without a list of exceptions by name.

## Tree cards and kinship lines

- Keep the styling direction of the local reference `sources/ui/card-layout-reference-20261124.png`: narrow vertical cards of equal size, a light surface, rounded corners, a thin border and a delicate shadow. The reference contains family information and is not included in Git.
- The top of the card is a large photo area with uniform margins. Below it, the first and last name centred in a noticeable weight, then the maiden/previous surname and brief additional information. Dates are aligned in the lower part of the cards.
- Do not stretch or distort pictures. Place the photo preserving its proportions; a new crop or a change of assignment is governed by the photo rules in `rules.md`.
- When there is no photo, use a calm placeholder with initials and a localized caption. Do not substitute generated faces or random stock portraits.
- Long names and additional surnames wrap. Do not truncate significant information so that people cannot be told apart; the full value is always available in the person details.
- Keep the markings of unknown and approximate dates. Do not turn the absence of a death date into a confirmed status of being alive.
- Coloured stripes, frames, line types and the legend keep their established meanings. Do not derive new facts about relatives from colour; the meaning of a link must be available without distinguishing colour.
- Provide readable gaps between generations and correct attachment of lines after moving and scaling.
- Agree any change of card sizes with the layout calculation and the line attachment points. A CSS change alone is not enough if the calculation uses the old sizes.

## Separation of family branches and card order

The user's decision of 24.11.2026. It applies to the whole tree on mobile devices and desktop, to all generations and to the calculation of the initial layout. Readability of kinship is more important than placement density; additional empty space is acceptable and preferable to mixing branches.

### Maternal branch on the left, paternal on the right

- For the main person the maternal branch takes the left area and the paternal branch the right. Their mother is placed on the left and the father on the right; their relatives spread upward inside the corresponding areas.
- Repeat the principle recursively: within each person's branch their mother and her relatives are placed on the left, the father and his relatives on the right. On every horizontal line keep cards belonging to their own family groups, rather than sorting the whole generation in one common queue.
- First reserve space for the whole branch with its ancestors and side relatives. Do not fill free space in one branch with people from another just for compactness or a short line.
- When one branch expands, increase the distances and move neighbouring family groups as a whole. Do not insert individual relatives of theirs between members of another family.
- Direct ancestors form the main frame upward from the main person. Side relatives grow outward from their family group and do not push direct ancestors out of their areas.
- Opening a card or searching only moves the viewing focus and does not flip the branches. Rebuilding around another main person is permitted only as a separate explicit action, if the task provides for it.

### Proximity on one horizontal line

| Priority | Placement rule |
|---|---|
| Highest | Confirmed current husband and wife are placed side by side as a single couple. No other relatives are inserted between them. |
| Next | Full brothers and sisters are placed next to their family group, outside the married couple. Proximity to them is more important than proximity to a former spouse. |
| After them | Former husbands and wives are placed farther from the main family block. The fact of a shared child does not raise their adjacency priority above the current spouse or full brothers/sisters. |

- The proximity priority applies within its own generation and its own branch. It does not change the generations, the kinship or the rule "mother on the left, father on the right", and does not mean that a brother/sister counts as a direct ancestor.
- A couple is treated as an indivisible block when placing side relatives. The descendants of a side relative stay in their own separate group and do not take the place of the spouse of a person from a neighbouring group.
- If the card of a sister or brother ends up between a person and the specified spouse, move the side relatives outward from the family block, keeping all bindings by ID. Do not swap information or photos instead of coordinates. A particular example of the user's rearrangement is BUG-005; personal details stay in the local source.
- If a child's parents are no longer a couple, keep both parent lines but do not depict them as current spouses. The child's line may be longer; it must not break a current couple or mix branches.
- Take the status of a current/former marriage and the fact that siblings are related only from confirmed data. The absence of a divorce date is not sufficient confirmation of a current marriage. When ambiguous, keep the data and ask the user; do not guess from a photo, surname or current adjacency.
- Spatial adjacency does not create kinship. Build all lines, relationship types and captions from the data; a rearrangement must not add, remove or reassign parents and spouses.
- By the user's clarification of 25.11.2026, an external second parent of shared children is placed closer to the corresponding relative, inside their family block, and not next to an unrelated ancestral branch. Take into account confirmed current couples and former relationships; the mere existence of shared children does not confirm a marriage. When the block expands, keep the relative aligned under their parent and move neighbouring groups as a whole. The specific IDs and the request are in the local materials of STORY-005.

### A child directly under a parent or a parental couple

The user's decision of 25.11.2026, task `BUG-001` in the [backlog](backlog.md). Apply to all similar family fragments on all generations, in both branches, on mobile devices and desktop.

- If a family fragment shows one child and one parent, the horizontal centres of their cards coincide: the child is placed directly under the parent on the next generation. A chain of such links must not turn into a staircase of shifted cards.
- If both parents are shown side by side, the centre of the child's card is under the midpoint between the centres of the parents' cards. The two parent lines meet above the child; from the junction point the line goes down along its axis, without an unnecessary sideways bend. With one parent the link runs along the common vertical axis.
- Centre precisely the child's card relative to the parent or couple; the child having a spouse or a neighbouring side family does not justify an arbitrary shift of it. Reserve space for the linked family blocks; on a collision spread the groups apart while keeping this alignment.
- Keep the generations, the branch sides, the integrity of current couples and the real links. This rule does not bring former spouses together into a current couple and does not require stacking several children on top of each other. Placing several children keeps separate cards and the rules of family groups.
- Apply to the initial automatic layout and its reset. Do not silently delete existing personal positions; the transition to the updated layout is governed by the preservation and archiving rules below.
- Local references: `sources/ui/child-alignment-20261125/problem-01.png` — `problem-05.png` show the problem, `target-06.png` the target alignment under a couple. The last image sets the centring principle, not exact sizes and coordinates. All the images stay outside Git.

### Children of each family under their own parents

The user's clarification of 27.11.2026, BUG-007 in the [backlog](backlog.md). Do not gather the children of all families into a compact row near the main person.

- First reserve under each parent/parental block the area of their children and side descendants. A single child follows the alignment above; several children are placed as a separate group, centred relative to their parents where possible. The common centre of the generation and the main person are not a target for shifting other people's children.
- Allow empty gaps between the children of different families so that they stay under their own parents. On a collision widen the family areas and move the linked groups consistently; do not fill free space near the main person with other people's descendants.
- A parent's position is also chosen by their own family area: do not hold them at the edge of a neighbouring branch at the cost of a long horizontal bundle of lines to the children. When needed, move the parental block above the group of children and bring a distant child closer to their brothers/sisters, consistently taking into account their own lower families. Adjacency without a confirmed marital link does not bind a parent with an unrelated card into an indivisible couple.
- Keep the generations, the branch sides, the integrity of current couples and the parent lines; former spouses do not become a couple for the sake of geometry. On a conflict show the necessary local deviation within the rules; do not perform a global compaction.
- The rule applies to the initial layout, its reset and the build geometry. Selection/highlight, search, zoom and language do not change the placement of family blocks. Old personal positions are preserved/archived under the rules in force.
- Locally, `sources/backlog/BUG-007/problem-packed-children.png` is an example of the problem and `target-children-under-parents.png` the target principle. The images contain real information and stay outside Git; they do not set new kinship facts.
- An additional example of the same BUG-007: `anisim-family-current.png` and `anisim-sergei-move-left-annotated.png` in the same folder show the need to move the parent and the distant son to the left. Apply the principle by the structure of the family block, not by fixed pixels/names; personal information and exact IDs stay in the local `request.json`.

### Side branches without crossing the neighbouring family

The user's clarification of 25.11.2026, BUG-004 in the [backlog](backlog.md): move the specified side relative to the right of the married block so that their descendants do not cross the neighbouring family. The exact IDs and the target order are in the local task materials.

- Space is reserved for the whole chain of descendants of the side relative. When moving to the outer side of the family block, move them consistently, keeping the generations and the alignment of the child under the parent.
- The choice of the outer side takes into account the area of the neighbouring children and the route of their lines, not only the free space on one generation. Do not run a side chain through the cards and the inner area of another family for the sake of compactness.
- Keep the integrity of the married couple and the real relationship types: a full brother of one spouse does not become a former spouse because of his position. The result is checked on the full tree, including relatives outside the original frame.

### Conflict resolution order and verification

1. Keep the correct IDs, relationships and generations.
2. Hold the maternal/paternal sides and the separation of family areas.
3. Ensure the adjacency of spouses and the proximity priority on the horizontal line.
4. In the fragments described above, align the child under the parent or the midpoint of the parental couple, reserving space for linked groups.
5. Separate cards and lines, increasing free space if necessary and keeping the alignment.
6. Only then reduce the overall width, the line length and the gaps, without breaking the previous rules.

- The automatic layout must follow these rules; there is no manual arrangement of cards.
- On a synthetic example, check a couple with a side relative and that relative's child: the side relative's child does not end up between the spouses. Separately check a current spouse, a full sister/brother and a former spouse with a shared child: the stated priority is respected and the parent lines are preserved.
- On every horizontal row, check the separation of left/right branches, including a tree with a very uneven number of ancestors. Empty areas are not a defect if they help to read kinship.
- An example of an undesirable layout is kept locally: `sources/ui/branch-layout-problem-20261124.png`. It is a reference for the problem, not a model of the target layout and not a source of new family facts. The screenshot contains family photos and details and stays outside Git.

## Branch colour unification

By the owner's command of 25.11.2026 the palette «Сад и небо» ("Garden and Sky") was adopted; the implementation and publication of the base STORY-001 are recorded in `sdlc.md`. The rules below define the light version; colour does not change geometry or family details. Additional colouring of the space behind the cards belongs to the separate STORY-004 and is not yet considered implemented.

- Four base hues are fixed to the known branches of the main person's grandparents: mother's mother — sage `#73884E`, mother's father — jade `#338572`, father's mother — blue `#4979AA`, father's father — lilac `#8B6A9E`. All known ancestors inside the corresponding region keep the base hue regardless of tree depth. If an ancestor appears in several regions, a stable mix of those hues is used.
- A descendant's colour is an equal visual mix of the colours of the two known parents in OKLab; it is not a genetic percentage. With one known parent, the main hue is inherited from that parent and the second segment of the strip is neutral. For a starting person with no known parents, the strip marks only the known family region; unknown ancestors are not invented. Fully unassigned origin defaults to neutral `#879088`; a separate explicitly specified side line may have a colour mark under the rule below.
- If the main person's known mother/father has no information about earlier generations, the region is marked with the general maternal `#588761` or paternal `#6E72A4` hue, without adding invented grandparents. An explicit sibling link may give a side record membership in the same region; a marriage link alone does not.
- Confirmed parent colours are kept in the two segments of the card's top strip. Its surface is 8% of the main hue on `#FFFEFB`, the tree background is `#F5F4EE`, the text is `#263A32`. The colours `#588761`, `#6E72A4` and `#637E84` are obtained by successive mixing of the four base hues.
- Parent lines blend smoothly toward the shared colour of the family junction and the child. The SVG and the Canvas of the explicit PDF export use the same intermediate OKLab colours; photos are not filtered. The marks for marriages and full siblings keep their own line types and labels.
- Colour helps to read already confirmed links and complements the spatial separation "maternal branch on the left, paternal on the right". The gradient does not replace correct placement of relatives.
- Mixing follows parent links from ancestors to descendants; it is not determined by screen coordinate or distance from the main card. Dragging, search, zoom and language change do not change branch membership.
- Apply colour to kinship lines, card strips and a delicate background tint. Photographs keep their original colours; names and dates stay high-contrast.
- Both parent lines must remain distinguishable up to the junction point. For the main person, the shared hue may additionally be accompanied by a strip with the colours of both branches, so that the origin of the mixed tone stays clear.
- Colour does not denote sex, nationality, genetic shares or confirmation of unknown family details. An unknown parent and a spouse who is not an ancestor of the main person must not create an invented colour contribution to her origin.
- The marks for marriage, divorce and other relations, the selected card and keyboard focus stay distinguishable regardless of branch colour. The meaning of links is kept through position, labels and line types, including for poor colour discrimination and in monochrome.

### Separate colour for an outside family line

Owner's clarification of 25.11.2026, STORY-005 in [backlog.md](backlog.md); implemented and published in a single update `46cc114`, checks are in sdlc.md.

- For an outside parent explicitly specified by the owner, a separate stable colour mark is allowed, distinguishable from the colour of the corresponding relative, the neighbouring family and the general neutral placeholder. This is a clarification of how a confirmed side line is displayed; the unknown surname and ancestors remain unknown.
- Do not assign a person the colour of a family line because of screen proximity, a shared child or an unconfirmed surname. The mark is assigned on the basis of confirmed membership/non-membership, is kept by stable identity and does not change on moving, search or language change. Do not solve the general scenario by checking names in code.
- Colour transitions to children follow only their confirmed parent links. A separate side mark does not recolour other people's ancestors or the main person without a corresponding kinship chain. Colour does not create a marital status.
- Apply the agreed hue to the card and the parent line; when background areas are added, use the same colour source. Keep distinguishability, contrast, original photos and the existing main palette of the other branches.

### Colour areas behind the cards

Owner's addition of 25.11.2026: the colour of the cards affects the surrounding background, so that the gradual mixing of branches can be read in the space of the tree too. The definition is `STORY-004` in [backlog.md](backlog.md).

- Behind the cards and along the connected branches there are wide soft colour areas made of the already computed hues. They fill part of the space between relatives and blend smoothly toward descendants; a small separate shadow around the frame is not enough for this.
- The maternal area stays recognisable on the left, the paternal on the right. Closer to the main person their hues gradually move toward her shared colour, keeping the original directions visible. Do not flood the whole screen with one uniform gradient.
- The source of the hues is the confirmed family regions and the calculation from STORY-001. Coordinates determine only the placement of the colour field, not a person's origin or a new colour. Chance proximity of cards, a former marriage and unknown parents do not create an additional inherited contribution.
- The fields are soft, with gradually fading edges. Where areas overlap, control the total saturation and lightness: a large family must not turn the background into a dark blotch or deprive the branches of distinguishability.
- The background lies beneath the links and cards. Card surfaces stay opaque enough for stable contrast of names, dates and photos. Kinship lines, their labels, selection, keyboard focus and the generation scale stay readable across the whole transition.
- The colour areas are attached to the tree: when panning and zooming they stay consistent with the cards and lines. Selecting a person and search do not recolour their origin. The background does not intercept touches, clicks or focus and adds no outer scroll.
- Movement happens only together with the tree or when the layout changes. Independent shimmering of colours and constant background animation are not required. On mobile devices the effect keeps control smooth; when rendering is simplified, keep the colour membership of the areas.
- The effect belongs to the site background. Do not regenerate the existing PDF and print kit, and do not carry the colour fields into them automatically.

## Service blocks on the main screen

Owner's decision of 25.11.2026, STORY-006 in [backlog.md](backlog.md): remove the three service blocks shown from the main tree composition on mobile and desktop, in all languages.

- Remove the space the blocks occupied as well; give the freed area to the tree. Save errors and edit conflicts of the local editor stay visible and clear.
- On 27.11.2026, together with manual card placement and client sign-in, the features these blocks belonged to were also removed (the layout archive, the move toggle, the prototype banner).

## Generation scale

Owner's requirement of 25.11.2026 — add a generation scale on the left; the definition is in `STORY-003` in [backlog.md](backlog.md). Implemented on 25.11.2026; checks and publication status are in `sdlc.md` and the task.

- The scale sits at the left edge of the tree area, compactly marks the existing horizontal generation levels from older to younger and does not replace them with years or age.
- The horizontal position of the scale is fixed at the edge of the viewport; the vertical marks move and scale consistently with the card rows. Panning does not renumber the generations.
- Reserve room for the scale when showing, fitting and centring the tree. It does not cover cards, the menu, the bottom actions or the details panel, does not enlarge the mobile header and does not create an outer scroll.
- Keep it readable at small scale and on a narrow screen; labels may be shown less often without changing their values. The scale does not intercept tree gestures. The text and the accessible name are localised in PL/RU/EN.
- Showing the level does not change kinship or generations; the new scale requires no change to the print kit or automatic regeneration of the PDF.

## Bottom panel and photo viewing

- The first state of the panel shows the name, photo, dates and quick jumps to the closest relatives, keeping part of the tree visible if the screen height allows.
- Full details, notes and sources are available after expanding or scrolling the panel. Existing details are not removed to simplify the first screen.
- Provide explicit close and expand actions. Gestures may complement the buttons but not replace them.
- Jumping to a relative updates the details consistently with the selected person. Closing the panel returns to the tree without an unexpected reset of zoom.
- Tapping a photo opens an enlarged view. Closing the photo returns to the previous panel and its scroll position.
- The menu and the modal panel manage focus, do not allow interaction with the closed background and release it after closing. Do not stack several unnecessary modal levels.

### Death fields and living status

Owner's requirement of 26.11.2026, STORY-008 in [backlog.md](backlog.md); the implementation is not yet verified.

- With a confirmed `isLiving: true`, hide the separate death date and place rows in Details, together with their labels and spacing, and in the editor the corresponding date/year and place fields. The living status and birth details remain available.
- When the status changes, update visibility immediately. Hiding does not automatically delete saved or entered details; on switching back the form returns them. Contradictions in the data are handled by the existing validation with a clear message.
- For a deceased or unknown status the fields stay available under the current rules. An unknown date does not mean the person is alive or dead. The short line of life dates on the tree card keeps `...` for confirmed-living people; this is a separate presentation.

### Sources via an info icon

Owner's requirement of 26.11.2026, STORY-009 in [backlog.md](backlog.md); target behaviour for now.

- Instead of a permanently expanded sources section, show a ⓘ button next to the name in the Details header. The full list opens on mouse hover, on keyboard focus and on click/tap; hover is not the only way to access it.
- Use a readable pop-up with scrolling for a long list, inside the screen bounds. The pointer may move to the content without closing it; text can be selected and links are accessible. Escape, a click outside and closing/changing the card close the pop-up.
- The button has a localised accessible name and a tap area of at least 44×44 CSS px; when there are no sources, do not show an empty action. The original texts, their order and the working links are kept; family data does not change.

## Contact details

**Deferred by the owner on 18.12.2026 (STORY-046): no contacts section and no Edit button exist; the rules below apply when STORY-010 is resumed.** Owner's decision of 26.11.2026, STORY-010 in [backlog.md](backlog.md): a section in Details and the editor, available only to the family with protected access. It depends on the backend per [firebase-backend-plan.md](firebase-backend-plan.md) and is not considered a feature of the client prototype.

- Optional fields: Facebook, Instagram, phone, WhatsApp, Telegram. In view mode show only filled-in contacts; hide an empty section. In the permitted editor the ability to add fields is kept. Do not overload the main tree cards with contacts.
- Clear labels and accessible names accompany links/actions. Do not place calls, navigate or send messages automatically on filling in/saving. Phone and WhatsApp may have different numbers; do not fill in values silently.
- Labels and errors are localised; the numbers, identifiers and URLs themselves are not translated. Long values wrap and do not create horizontal scroll; controls are available by keyboard and touch.
- Interface visibility matches server permissions. Contacts are unavailable to a guest and are not included in public JSON, JS snapshots or offline packages even when the section is hidden. After sign-out/revoked access, the former contacts do not remain visible to the next user. Do not promise privacy based on a client-side sign-in alone.

## Stories and the photo archive in a person's details

An idea of the user from 25.11.2026, formalised as two separate epics: EPIC-001 "Family stories" and EPIC-002 (photo archive) in [the backlog](backlog.md). The visual rules of EPIC-001 were approved by the owner on 07.12.2026 ("Approved as is", the fourth round of decisions on the epic) from the designer's mockup. This is the target behaviour: EPIC-001 was decomposed into STORY-028…038 (07.12.2026), implementation is not done yet, the status is in `sdlc.md` and the backlog. The rights, storage and data model of stories are in EPIC-001 and [rules.md](rules.md); this section covers only the look and behaviour of the interface.

**Reference:** [mockups/epic-001-family-stories.html](mockups/epic-001-family-stories.html) — static renders on the site styles, desktop 1440 and mobile 390, all data fictional. The captions in the mockup are in Russian; in the product all captions, hints, errors and accessible names come from the PL/RU/EN/UK translation system. If the text of this section and the mockup differ, this section prevails.

### Common to stories and the photo archive

- When adding a story the user chooses the related people from the tree; when adding a photo to the photo archive (EPIC-002), the people pictured in it. Links are by permanent IDs. Do not identify people automatically by appearance or by matching names.
- One story or photo is shown in the Details of every linked person; it is one record with several links, not independent copies.
- Keep the basic information, the closest relatives and the current main portrait. A linked picture does not replace the portrait automatically.
- Returning from a full story or an enlarged frame keeps the position of the panel and the tree under the general navigation rules.
- A guest sees none of this: no section, no tab, no menu item, no add buttons, no counters; the guest snapshot and the guest mobile header do not change. Everything below is shown only in "family" mode (after sign-in, STORY-027).
- The author's text is not translated and not executed as HTML; it is shown in the author's language whatever the interface language. Long words and names wrap without horizontal scrolling in all four languages.
- Photo archive EPIC-002: the working name of the section is not approved; the public visibility, rights and moderation of the photo archive are not agreed.

### Name and entry points

- The approved name of the section is "Семейные истории" ("Family stories"; the PL/EN/UK translations come through the translation system, when the story is written up). The section in Details has a shorter name, "Истории" ("Stories").
- Entry points: the "Истории" section in a person's Details, the "Семейные истории" tab, a mobile menu item.

### The "Истории" section in Details

- Placed after "Семья" and before "Жизнь". The section heading contains the button "+ Добавить историю". The order "Family → Stories → Life" applies only in "family" mode; the guest snapshot keeps the previous order "Life → Family" (owner decision of 08.12.2026, STORY-032).
- The section is absent altogether (and no story requests are made) if the stories API is off (`/me` → `stories:false`), if the API has no `/me`, or if the `/me` response has not yet arrived (owner decision of 08.12.2026, STORY-032).
- Shows the 3 latest stories of the person, newest first by date added. A story row: a thumbnail of the first photo with a "+N" mark when there are several photos, title, author and date added, 2 lines of text, like and comment counters. Marks in these rows are plain text, not links.
- Details shows only counters (a heart and a number, comments and a number); there is no like button and no list of those who liked here. A filled heart in the counter means "I have already liked it".
- The link "Все истории (N) →" (when N > 3) opens, once STORY-036 is released, the "Семейные истории" tab with a filter on this person. Until STORY-036 is released (owner decision of 07.12.2026, fifth round; STORY-032), the link opens the full list of the person's stories in the same panel: newest first by date added, with the same rows as in the section; the back button "‹ [name]" returns to Details with the scroll position kept. There is no new modal level and no separate card view for this list.
- Empty: "[Name]: no stories yet. Tell the first one — it will appear for all of its participants." (shown in the product as "[Имя]: историй пока нет. Расскажите первую — она появится у всех её участников.") and an add button. The name is in the nominative case, as on the card; the same in PL/EN/UK (owner decision of 08.12.2026, STORY-032: names are not declined automatically).
- The temporary list "Все истории (N)" (until STORY-036; owner decision of 08.12.2026, STORY-032): the heading "Все истории (N)", rows identical to those in the section; in the panel header, instead of "КАРТОЧКА ЧЕЛОВЕКА", there is "ИСТОРИИ" and the back button "‹ [name]" (tap area at least 44×44). From a story opened from this list, "back" returns to the list (to the row of that story); from the list, to Details with the previous scroll and focus on "Все истории (N) →". Esc in the list is also "back"; the panel does not close.
- The button "+ Dodaj historię" opens the story editor in the same panel (STORY-033: title, participants with "+", text, a draft per account, "Zapisz" only after the server's answer, sticky bar on desktop, full screen with Save at the top on a phone); the stories flag in production is switched on only by the owner's decision.

### Story editor

- Opens in the same panel as Details (owner decision of 07.12.2026, third round): no new modal level appears, the panel heading is "Новая история · [name]". Below the heading is an explanation: the story will become visible to all signed-in family members immediately after "Сохранить", guests do not see it.
- Fields: "Название", "Участники (N)", "Текст", "Фото (N из 3)".
- Desktop: "Отмена" and "Сохранить" are at the bottom in a sticky bar, as in the existing editor; the draft line is in the same bar, to the left of the buttons.
- Mobile: the editor is full screen; "Сохранить" is at the top in the editor header (the keyboard covers the bottom), the draft line is under the header; the "@" suggestion is pinned to the keyboard, the text is reachable by scrolling above it.
- When opened from Details, the current person immediately becomes a participant (as if added through "+"). When opened from the "Семейные истории" tab with an active filter, the people from the filter immediately become participants with a `+` badge (they can be removed with the cross); with no filter there are no participants (owner decision of 07.12.2026, fifth round; STORY-036).
- Required fields (owner decision of 07.12.2026, fifth round; STORY-033): "Название", "Текст" and at least one participant. On "Сохранить" with an empty field the story is not sent; the error is shown as text next to the field itself (not only by the border colour), the field is tied to it through `aria-describedby` and `aria-invalid`, and focus moves to the first field with an error. The error texts come from the PL/RU/EN/UK translation system.
- Editing a published story opens in the same editor with a heading made from the story title; there is no draft when editing, and the draft line is not shown. Closing an edit ("Отмена", back, Esc) with unsaved changes asks "Отменить изменения?" with the actions to discard the changes and to continue editing; without changes the editor closes without a question.

### Participants and marks

- A mark is the author's text with a link to a specific person. It is added by typing "@" and the beginning of a name and choosing from the suggestion; the suggestion shows a portrait or initials with the branch band, name, years, a kinship hint and the line; controls: ↑↓, Enter — mark, Esc — leave as plain text. A name not chosen from the suggestion creates no link.
- The own display text of a mark (for example, "бабушка Маня") and a change of person are done by pressing the mark in the editor. Without its own text, the name as on the card is shown.
- In the editor a mark is blue text on a light background (`#e9f0fa`), so that it is visible as a single object.
- The participant list: each one is a mini card (initials or a portrait with the branch band, name, years) and a badge of the way of adding: `@N` (blue) — marked in the text N times; `+` (green) — added with the button, with no mark. Under the list is a short legend of the badges. Buttons "+ Добавить участника" and "@ Отметить в тексте"; on mobile the participants are compact chips with badges and a "+ Участник" chip.
- A participant with a `+` badge can be removed with the cross (×, tap area 44×44). A participant with `@N` has no cross: they can be removed only by erasing their marks in the text.
- Erasing a person's last mark removes them from the participants, even if they were also added through "+" (owner decision of 07.12.2026). Right above the text a message appears: "[Name] removed from participants: you erased their last mark in the text." (in the product: "[Имя] убран из участников: вы стёрли его последнюю отметку в тексте.") with a "Вернуть" button; "Вернуть" restores the erased mark in the text at its former place and brings the participant back.
- In a full story the marks are links of colour `#2b5ea7` with an underline (dotted in the mockup, solid on hover) and a pointer cursor; pressing one opens that person's Details in the tree. The link colour differs from the branch colours; the distinction does not rely on colour alone — the underline is mandatory.
- Implementation notes (STORY-035, 08.12.2026): pressing a mark (or Enter/Space on a focused mark) opens a small settings box under it with the own text (up to 100 characters; blank means the name from the card), a reset "Użyj imienia z karty", "Zmień osobę" with the same search, and "Gotowe"; Esc closes it and returns to the mark. When the person of a mark is changed (nothing is erased) the old person stays in the list only if the button added them ("+"); otherwise they leave without a notice. On a phone the suggestions are pinned to the bottom of the visible screen (above the keyboard), at most about 40% of its height, with rows of at least 44 px, and the written line is scrolled above them.
- A person deleted from the tree or merged with another: the mark and the participant row stay with the saved text, but in grey (`--muted`), without a link and without an underline; no navigation to them is offered.

### Story photos

- Up to 3 photos, up to 10 MB each: JPEG, PNG, WebP, HEIC (HEIC from an iPhone is converted automatically). The hint under the field states the limits and says that geotags are removed on upload and that the photos are not cropped and do not become portraits.
- The preview and the gallery show the whole frame (`object-fit: contain`) on a neutral background, without cropping, retouching or filters. A story photo is not assigned as a portrait.
- Upload is shown by a progress bar and a percentage on the preview; an uploaded preview has a delete button ×.
- In a full story the gallery comes after the text; pressing it opens the existing photo viewer.

### Full story

- Opens in the same panel; the back button "‹ [name]" returns to Details with the scroll position kept (owner decision of 08.12.2026, STORY-032, refines the navigation):
  - in the panel header, instead of "КАРТОЧКА ЧЕЛОВЕКА", there is "ИСТОРИЯ" and the button "‹ [name]"; the tree under the panel does not move;
  - a story opened from the temporary list "Все истории (N)" returns on "back" to the list, otherwise to Details; focus returns to the row of that story;
  - Esc in a full story is "back" (like the button "‹ [name]"), the panel does not close; Esc in Details closes the panel, as before;
  - on a phone, opening a full story expands the sheet to full screen ("Свернуть" returns the usual height), and the tree does not move.
- Order: title; the author as a person from the tree (a mini card with the branch band, years; an author without a link — see "Author without a link to a card") and the date added; "Участники (N)" — chips leading to the person in the tree; text; gallery; likes row; comments.
- The story's author and admin see the edit and delete actions; deletion comes with a confirmation that it cannot be restored.

- Author without a link to a card (owner decision of 07.12.2026, fifth round; STORY-030): if the link of the author's account is removed or their person is deleted from the tree, instead of a mini card and name there is the caption "Член семьи" in `--muted` colour, with no mini card, portrait, initials, branch band or link; the date added stays. The caption is localised in PL/RU/EN/UK. The same rule applies in story rows in Details, on the tab cards, for commenters and in the list of those who liked. The caption is read by the current link: when admin changes the link, the materials are shown under the new person.

### Likes

- One toggle button (`aria-pressed`) with a heart and a number. A given like is a red filled heart (`#b4463a`; on the button the text is `#9c3a30` on a light red background); a not-given one is an outline heart. One like per person, pressing again removes it.
- Next to it, who liked ("Анна Лесная, Тимофей Корн и ещё 6"); pressing it opens a list of people from the tree (mini cards), closed with Escape and by pressing outside. A person who liked without a link to a card or deleted from the tree is a "Член семьи" row in `--muted` colour, with no mini card, portrait or link (see "Full story"); in the short caption next to the button such people are counted in "и ещё N" ("and N more").

### Comments

- The heading "Комментарии (N)"; a flat list without replies, oldest first. A comment: the author's mini card, name, date, text; one's own is marked with the label "вы". A commenter without a link to a card or deleted from the tree gets the caption "Член семьи" in `--muted` colour, with no mini card, portrait or link; the date and text stay.
- No editing. "Удалить" is on one's own comment, and for admin on any. The confirmation is embedded in the comment: "Удалить комментарий? Восстановить будет нельзя." ("Delete the comment? It cannot be restored.") with a delete button (dark red) and cancel.
- The comment form is under the list: a field and a send button.

### The "Семейные истории" tab

- Desktop: the switch "Дерево | Семейные истории" in the toolbar (segmented, the selected item has a white background, bold text and a border). On the tab the search and the tree zoom are hidden; on return the tree keeps its position and zoom. The tab address reflects the filter (`#stories?people=ID1,ID2`).
- The tab heading, the button "+ Добавить историю", the filter below.
- The filter is a field with people chips "like tags" (search as in "Найти человека"), a chip has a remove cross. Stories that contain all the chosen people are shown; above the list are the number of results and "Сбросить фильтр". The matching people are highlighted in the participant chips on the cards.
- Story cards in one column (up to ~780 px), newest first by date added: title, author and date, 3 lines of text, photo thumbnails, participant chips, counters. Marks in the cards are plain text.
- Mobile: header 56 px, the second line of the header is "Семейные истории"; the filter under the header; "+ Добавить историю" is a floating button at the bottom taking the safe area into account, not covering the last card.
- Empty tab (no stories at all yet; owner decision of 07.12.2026, fifth round; STORY-036): "Семейных историй пока нет. Расскажите первую — её увидит вся семья." and the button "+ Добавить историю"; the filter is not shown. This state differs from a filter with no results.
- Filter with no results: "Нет историй, где есть все выбранные люди: [chips]. Уберите кого-то из фильтра." and "Сбросить фильтр".

### Draft on the device

- A draft exists only for a new story; when editing a published one there is no draft (see "Story editor").
- An unfinished story is saved as a draft on this device, tied to the account. The editor always shows the line "Черновик сохранён на этом устройстве · [время]. Другие члены семьи увидят историю только после «Сохранить»." A draft must not be presented as published material.
- The draft is deleted on sign-out, on an account change and (by default, the owner may change it) on access revocation; photos are not stored in the draft (by default). Starting another story is possible after the user explicitly deletes the draft.

### States

- Loading: skeletons of the same size as the content (as in STORY-021), the animation is off under `prefers-reduced-motion`.
- Saving: "Сохранено. История видна всей семье." — only after the server's answer.
- Save error: "Нет сети — история не сохранена. Текст остался в черновике на этом устройстве." and "Повторить". Errors do not delete the draft, the text or the photos already uploaded.
- Photo error: "Фото N не загрузилось (больше 10 МБ). История сохранится без него, или выберите другое фото."
- Required-field errors are at the field, see "Story editor".
- Empty in Details, empty tab and empty filter — see "The "Истории" section in Details" and "The "Семейные истории" tab".

### Account not linked to a card

Final by the owner's decision of 07.12.2026, fifth round (STORY-031).

- Everything can be read: stories, comments, the counter and the list of those who liked. In place of "+ Добавить историю" (in Details and on the tab, on mobile instead of the floating button), the like button and the comment form there is the explanation "Ваш аккаунт пока не связан с карточкой в дереве. Укажите себя, чтобы писать истории, комментировать и ставить лайки." and the button "Это я — выбрать карточку" (tap area at least 44×44). There is no separate invitation, banner or dialog right after sign-in.
- "Это я — выбрать карточку" opens a card chooser: tree search as in "Найти человека" (name, years, line); after the choice, a confirmation with a mini card of the chosen person (a portrait or initials with the branch band, name, years) and confirm and cancel buttons. Cancel and Esc save nothing, and focus returns to the "Это я — выбрать карточку" button.
- After confirmation the link takes effect at once: the explanation is replaced by the add button, the like button and the comment form, without a reload.
- A card already linked to another account: the message "Эта карточка уже связана с другим аккаунтом — обратитесь к владельцу дерева" ("This card is already linked to another account — contact the tree owner"); the link is not created, and the user may choose another card.
- The link cannot be changed or removed in the interface: there are no such actions in the panel or the menu (only the tree owner does it).
- All texts, errors and accessible names come from the PL/RU/EN/UK translation system; a guest sees none of this.

## Guest view (public tree)

Owner decision of 10.12.2026, STORY-039 in [backlog.md](backlog.md) (mockup C chosen; D-1..D-4 approved with the numbers below; test detail stays in the card). Target behaviour; implementation status is in `sdlc.md`. This section applies to the guest (the static snapshot before sign-in) only and replaces, for guests, the rules of "Mobile composition", "Navigation, search and gestures", "Cards in the tree and relationship lines", "Service blocks on the main screen", "Generation scale" and the "calm family style" principle. Family mode after sign-in keeps the current site and all the rules above unchanged.

- **Only the tree.** The guest sees the tree on a painted paper background, a language select and one sign-in button ("Jestem z rodziny" / "I'm family" / "Я из семьи" / "Я з родини"). No header, title, search, legend, hint, PDF button, view controls, generation scale or Details; nothing of this is hidden-but-focusable.
- **Controls.** The select and the button keep the look of the family site (Arial, white, 1 px `#dbe2d9` border, 9 px radius, `#244f3c` / `#23392f` text) and are **44 px high** (owner decision 10.12.2026); the family site keeps 42 px. Fixed at the top right, respecting the safe area, never moving or scaling with the tree, not overlapping each other at 320 px.
- **Shield card.** A shield face with one of four thorny frames (raven, rose, ring, pocket watch) chosen by a fixed function of the permanent ID (the same on every load, language and device, independent of sex, marriage or status). Content: portrait (colour, no filter, no stretching; a calm placeholder without a photo), first name, last name, years only, birth city. No maiden name, notes, death place or sources. Text at 100 % zoom, EB Garamond (fallback `"Iowan Old Style", Georgia, serif`): first name 13.5 px / 500, last name 14.5 px / 600, years 11.5 px tabular, city 11.5 px italic; floor 11 px for every card line. Each line is one line (`nowrap`, no font shrinking); what does not fit is cut with an ellipsis (per-line width constants measured from the frame art; city about 10-11 characters). Ellipsis box keeps descenders and diacritics (line height 1, 0.2em padding offset by a negative margin). Ink: light face `#2f2a26` / `#5f564e`, dark face `#f6efe0` / `#d9cfbb`, at least 4.5:1. The full text is the card's accessible name and the tooltip (below).
- **Selection.** A tap selects the person and shows the whole line (selected person, all ancestors, all descendants) as dark shields with darker, thicker vines; the selected shield also gets a gold ring (4 px gold `#d4a62e` hugging the shield plus a 1.5 px outer line `#2f2a26`; gold never stands alone); the state is also carried by `aria-pressed`, not by colour alone. A second tap, double click, Enter/Space on a selected card or any other gesture opens nothing (no Details, photo or story request). Tapping the paper or Esc clears the selection. One Esc press hides the tooltip and clears the selection. Touch: a tap that misses every shield by less than 22 screen px selects the nearest shield; 22 px or more counts as a tap on the paper. A double tap (within 300 ms and 30 px) or double click zooms x2.5 around the point, clamped to 1.3, without animation under reduced motion; it opens nothing and keeps the selection.
- **Connectors and background.** Thorny double vines with an ivy-leaf arrowhead at the child, one vine between spouses, a light halo for readability. The background painting is fixed to the screen and calm (owner decision of 16.12.2026, option C of STORY-044): a veil over it (`--guest-veil`, colour `rgba(240,230,205, veil)`; value in "Implementation values"), saturation 0.7 and a 2 px blur on the static painting layer (the layer is inset by -16 px so the blurred edge stays off the screen), still multiplied onto the paper texture `guest/paper.jpg`. Behind the tree sits a feathered pale paper panel, `radial-gradient(closest-side, rgba(248,242,226,.9) 62%, rgba(248,242,226,0) 100%)`, sized to the bounding box of all cards plus `max(40px, 12% of the smaller viewport side)` on every side (tree pixels, recalculated on resize and rotation). It is always shown (also for a small tree), is the first child of the panning and zooming layer (it moves and scales with the tree, under the vines and cards, takes no pointer: a tap on it is a tap on the paper), has no border or shadow, never uses `backdrop-filter`, and exists only in the guest view (not in family mode, the local editor or print). Measurable targets on a 1280x800 start view: luminance spread of the background in the tree band (20 px grid patches in the card bounding box free of cards, vines and controls) at most 1.6:1; vine core against its halo at least 4:1 on rendered pixels at 5 or more points and a median of at least 4:1 over all measured points (the minimum is recorded; a strand is about 1.3 px wide at the start scale, so a point at the edge of a strand is lighter and "every point" cannot be required). Only the tree layer pans and zooms (wheel and pinch zoom the tree around the pointer, drag pans). The start view and the minimum zoom show the whole tree: `min(1, (width - 32 - insets) / treeWidth, (height - 68 - 16 - insets) / treeHeight)`, i.e. margins 16 px left, right and bottom plus safe area and a top band of 68 px plus the top inset, so the first row starts below the controls; a tree that fits is not enlarged. The maximum is 130 %; the tree cannot be dragged completely out of view; a drag never selects a card. Reduced motion: no animated zoom or pan.
- **Keyboard.** The first tab stop is a skip link (PL "Przejdź do drzewa", EN "Skip to the tree", RU "Перейти к дереву", UK "Перейти до дерева"): hidden until focused, then top left at `12 px + safe area`, 44 px high, look of the controls, above the tree; activation focuses the first card and hides it. Cards are focusable buttons in reading order (generation by generation, left to right); Enter/Space selects; the focus ring is two bands outside the element box, 2 px `#fffdf8` inside and 3 px navy `#12294d` outside (5 px, screen-constant, drawn above the frame art, focused card raised), separated from the selection ring by a 2 px gap; the focused card is brought into view. `+` / `-` zoom by 1.25 around the focused card (viewport centre if the tree itself is focused), arrows pan 80 px (Shift 240 px), `0` shows the whole tree again, Esc clears the selection; there is no focus trap.
- **Control row.** At `top 12 px + safe-top`, `right 12 px + safe-right`, gap 8 px, select then button; select font 16 px up to 600 px width (no iOS focus zoom) and 14 px above, button 14 px. If the row does not fit at 320/390 px in some language, the button wraps under the select and the top band grows to 120 px.
- **Tooltip.** Fixed overlay outside the zooming layer, screen-constant size: Arial, background `#fffdf8`, 1 px `#ddd3bf` border, radius 9 px, padding 8 x 12 px, text `#2f2a26`; names bold 14 px, years 13 px, city 13 px italic (omitted if unknown); max width 260 px or viewport - 16 px, up to 4 lines; `pointer-events: none`, `aria-hidden`. Placement: centred above the card with an 8 px gap, else below (the 68 px top band counts as occupied), then right, then left, last resort clamped; at least 8 px (plus safe area) from every edge, not covering the selected card where possible. Timing: mouse after 250 ms hover, keyboard immediately on focus, touch while the card is selected (hidden during drag/pinch); 100 ms fade, none under reduced motion.
- **Touch targets.** The language select and the sign-in button are at least 44 px high (see above); there are no other on-screen controls, except those of the sign-in panel while it is open (see "Sign-in panel").
- **Implementation values (measured, STORY-039, background re-measured in STORY-044).** Background of option C (`web/guest-view.css`): the veil is `--guest-veil: .65`, not the designer's .5 and not the .28 of STORY-039: on the synthetic 12-card tree at 1280x800 the .5 of the mockup measured 1.79:1 of luminance spread in the tree band and missed the 1.6:1 target, .6 measured 1.61:1, .65 measures 1.53:1 (2560x1080: 1.46:1, 390x844: 1.57:1; the old background .28 measured 2.41:1 by the same method). The panel gradient, saturation .7 and blur 2 px are as designed. Measured on the 1280x800 start view (`tests/test_guest_view_e2e.py`, TC-STORY-039-16 and TC-STORY-044-01): 378 of 1080 grid patches are free of cards, vines and controls; the darkest patch is `rgb(208,195,173)` and the lightest `rgb(246,240,223)`; dark-face edge against the darkest patch 7.15:1 (3.40:1 on the old painting), navy ring against it 8.34:1 (3.96:1 before), outer line against it 8.17:1, ink on the light face 11.4:1, secondary 5.8:1, light text on the dark face 10.8:1, secondary 8.0:1, white band on the dark face 12.2:1, gold ring against the dark face 5.5:1 and against its outer line 6.3:1. Vine core against its halo is measured on rendered pixels at 34 points along the vines (darkest pixel of the 3x3 neighbourhood of a strand point against the halo pixel at the same point; the strand is about 1.3 px wide at the start scale): median 4.7:1, 22 of 34 points at 4:1 or more, minimum 3.2:1 (the 8.5:1 of STORY-039 compared two constant colours, not pixels). Text-line widths (px at zoom 1, measured on the frame images: for each line the free run of transparent pixels around the centre over the middle 70% of the line height, minimum over the four frames and all rows, floored; QA found the first set of numbers touched the thorns at the bottom, so the years and city lines also moved up 2 px): first name 74, last name 69, years 70, city 56. An approximate year keeps its mark on the card as "~" before that year ("1952 – ~2001"); the note text itself is in the tooltip and the accessible name (`GenealogyGuestLogic.TEXT_WIDTH`, CSS `--gc-width-*`). Vines end 18 px under the top of a child card; adjacent spouses in one row are joined by a straight vine between the facing sides (6 px inset), other spouse links keep the arch. Arrow keys move the view in the arrow direction (Shift: 240 px, otherwise 80 px), `+`/`-` zoom by 1.25, `0` fits the tree, Escape clears the selection. Fonts: EB Garamond subset (latin-ext + cyrillic), self-hosted woff2, licence `web/fonts/OFL.txt`; images and fonts together 1.40 MB. Not measured on pixels: the gold ring pair and its outer line (checked only by the static colour constants in `tests/test_guest_view.cjs`).
- **Privacy.** Nothing is requested from Firebase, Storage or the API before the sign-in button is pressed; the new images are static files of the site.

### Sign-in panel

Owner decision of 12.12.2026, STORY-042 in [backlog.md](backlog.md) (choices A-E approved as recommended). Target behaviour; implementation status is in `sdlc.md`. Values below are the approved ones; test detail stays in the card.

- **Entry.** The existing sign-in button opens the panel for everyone (Google is two taps: button, then Google). The button keeps its label and gets `aria-expanded` and `aria-controls`; pressing it again closes the panel. Opening makes no request; the SDK preload trigger stays as in BUG-009. One shared panel serves every place that starts a sign-in (guest button, family-site header button and mobile menu item shown to a not-signed-in visitor, the editor's Google sign-in message); the menu closes first. In signed-in family mode the form is not built.
- **Geometry.** Non-modal `role="dialog"` (no `aria-modal`, no focus trap) labelled by its heading, above the tree and below the control row. Top = bottom of the control row + 8 px (follows the 120 px band at 320 px); right `12 px + safe-right`; width `min(360px, 100vw - 24px - insets)`; padding 16 px; max height `100dvh - top - 12 px - safe-bottom`, scrolls inside (`overscroll-behavior: contain`); a focused field is scrolled into view. Face `#fffdf8`, 1 px border `#dbe2d9`, radius 9 px, shadow `0 8px 24px rgba(35,30,22,.35)`. While open the tree is `inert` under a scrim `rgba(35,30,22,.50)`; the control row stays above it. **A tap on the scrim never closes the panel** (nothing typed is lost); it closes only by the close button, Esc, Back or the sign-in button.
- **Order.** Heading (Arial 18 px bold `#23392f`) with a 44x44 close button "×" (accessible name "Zamknij" / "Close" / "Закрыть" / "Закрити"); the Google button (full width, 48 px, white, border `#7a8a7e`, existing label, no logo); a separator "lub" / "or" / "или" / "або" (14 px `#65736a`, 1 px `#dbe2d9` rules); e-mail field; password field; message slot; primary button; "forgot password" text button (44 px, full width, `#244f3c` 14 px, underlined, below the primary button). No sign-up control anywhere.
- **Fields.** Visible labels above (14 px bold `#23392f`), never placeholder-only. Fields 48 px, 16 px text at every width, border `#7a8a7e`, radius 9 px. E-mail: `type="email"`, `autocomplete="username"`, `inputmode="email"`, no auto-capitalise/correct, no spellcheck. Password: `type="password"`, `autocomplete="current-password"`. A real `<form novalidate>`; the site validates itself, on submit only. No minimum length on sign-in.
- **Show/hide.** A text button inside the password field (min 44x44, 14 px `#244f3c`): "Pokaż"/"Ukryj", "Show"/"Hide", "Показать"/"Скрыть", "Показати"/"Сховати"; the accessible name changes with the state ("Show password" etc.); no icon, no `aria-pressed`. Hidden again on submit and close; a language change keeps the state.
- **Keyboard and Back.** Focus order: sign-in button, Google, e-mail, password, show/hide, primary, forgot, close. On open focus goes to Google; on close it returns to the sign-in button. Focus ring as elsewhere (2 px `#fffdf8` + 3 px `#12294d`). Enter in a field submits. Esc closes, clears the password and resets show/hide. Opening pushes one history entry carrying a state object only (no hash, no `?`, no e-mail); Back closes the panel without leaving the site; any other closing and a successful sign-in consume that entry silently.
- **States.** While waiting: primary button disabled and labelled "Logowanie…", fields read-only, `aria-busy`, no spinner. After a failed attempt the password is cleared and focused, the e-mail stays. Success closes the panel and opens family mode. The message slot (`aria-live` from open) has two looks, each with a character so colour is never the only signal: error ("!", `#9c3a30` on `#fbefec`, left border `#b4463a`, `role="alert"`) and status ("✓", `#1f5a3a` on `#eaf4ec`, `role="status"`); a field in error gets a 2 px `#b4463a` border. Messages are stored as keys and translated in place; field-level errors sit under their field (`aria-describedby`, `aria-invalid`). "Forgot password" shows the same neutral message for every address, with no spam-folder hint, and is disabled for 60 s with a visible countdown (`aria-hidden`, kept in page memory only; a network failure does not start it). Full texts in four languages are in the STORY-042 card.
- **Language select while open.** Stays above the scrim; a change relabels the panel in place (inputs are not recreated), so typed e-mail, password, caret, show/hide state and focus are kept; `lang` is set on the panel and the cooldown continues. Width does not depend on the language; a label that does not fit wraps, never clips.
- **Widths.** 1280: 360 px wide at the top right. 390: 366 px, 12 px from each edge, fits 390x844 without scrolling. 320: 296 px, starts below the wrapped row, password field leaves at least 190 px for text. Short landscape: the panel scrolls inside; the control row stays reachable. Contrast figures are in the card (all text and borders at least 4.5:1 / 3:1; scrim `.50` keeps the panel edge readable over the painting at 5.06:1 and over the family site's light surfaces at 3.2:1 or more).

## Visual system and texts

- Reuse the project's existing fonts, colours, icons and components. Keep shared values in CSS variables/tokens; do not create a separate style for every new button.
- Keep the calm green palette, light surfaces and a clear text hierarchy. The highlight of the selected person must be more noticeable than decorative details.
- In the death-date position show `...` for a confirmed `isLiving: true`; `?` means an unknown death date with an unconfirmed living status. The user's confirmation applies only to the people they named; a missing date or the presence of a photo does not confirm a living status. The source and the specific list for `BUG-002` are kept locally, see [backlog](backlog.md).
- Do not shrink text or tap areas to save space: first move secondary elements into the menu and change the composition.
- Person-mention links in story text (EPIC-001, approved by the owner on 07.12.2026): colour `#2b5ea7` (in the mockup, the CSS token `--mention`) with an underline and a pointer cursor. The colour is deliberately different from the green palette and the branch colours; in the editor the background is `#e9f0fa`. A mention of a person removed from the tree uses the `--muted` colour, with no underline and no link. Details are in "Stories and the photo archive in person details".
- Use short, clear action labels. Every single-icon button must have an accessible name; essential information must not depend on hover.
- Follow the project's current language mode. Once PL/RU/EN are connected, take all new labels, hints, errors and accessible names from the translation system and check them in all three languages.
- Switching the language updates the tree cards and an already open details panel in the current view, including the available current translations of text fields. Keep the selected person, position and zoom. A missing translation of an individual field is handled per `rules.md` and must not hide the general error of applying the chosen language; do not invent unconfirmed name variants. The regression scenario is `BUG-003` in [backlog](backlog.md).
- Translations must not change the confirmed spelling of names, dates, relationships and permanent IDs. When a translation is missing, act according to the project rules and do not invent information.
- Loading, no-results and error states must be clear. A temporary error does not remove the tree, the current selection or unsaved edits.
- In the browser editor keep an explicit indication of where changes are saved and that nothing is published automatically. Significant messages about edits must not be hidden as a decorative status.

## Accessibility and responsiveness

- Effective tap areas are at least 44×44 CSS px, without overlaps. Input fields on mobile devices have a text size of at least 16 CSS px.
- Keep sufficient contrast, a visible keyboard focus, and semantic buttons, fields and dialogs. Mark the selected state also with a shape, a border or a caption.
- The menu, search and panels are keyboard accessible, close on Escape, and focus returns to the element that opened them. On an explicit jump to a person, focus may move to their card.
- Scrolling a panel must not move the tree beneath it. The keyboard, enlarged text and orientation changes must not block closing, input and the main actions.
- Respect `prefers-reduced-motion`. Animation is never the only way to communicate a selection, a transition or an error.
- When the width changes, keep the selected person and the view state; do not reload data for the sake of an adaptive switch.

## Boundaries of design changes

- The public mode and the local prototype are defined by the current phase in `sdlc.md`. Design does not grant new permissions and does not add server writes.
- Keep search, viewing of cards and photos, navigation between relatives and PDF download. Moving an action into the menu does not mean removing it.
- Do not regenerate the PDF automatically when the design or data changes. An explicit user export is kept; the print format need not repeat the mobile composition.
- Do not change family information, relationships, assigned photos or the personal layout merely for a prettier mockup.
- Use synthetic data for committed mockups and checks. Real photos, family records and screenshots containing them stay out of Git.
- Design changes are not permission to push or deploy. Publish only as part of the corresponding user command and the procedures in `deploy.md`.

## Checking readiness of an interface change

The print kit for the school applique is checked separately under the next section; the mobile interface requirements do not apply to it.

1. Check the affected scenarios at widths 320, 390 and 430 CSS px, in a short landscape window and on desktop. Check mobile Safari and Chrome if they are available; state explicitly where only emulation was used.
2. Check the first screen: a compact header, a readable initial view, accessible bottom actions, and no permanent search or arrangement panels.
3. Check tree panning, zoom, tapping after a drag, return to the main person and the tree overview.
4. Check search with the on-screen keyboard, an empty result list, selecting a result, opening and closing the panel, jumping to a relative and viewing a photo. Make sure the context is kept.
5. Check long names, additional surnames, missing photos, incomplete dates and translations in the supported languages; text and buttons do not overlap.
6. Check the keyboard, focus, Escape, tap areas and behaviour with enlarged text. Keep the visual-check evidence outside Git if it contains family information.
7. Run the checks for the changed area from `sdlc.md`. For a documentation-only edit, reviewing the diff and links and running `git diff --check` is enough; a build and a PDF are not required.
8. In the report, separate what is implemented from what is proposed, the local check from the published result, and the environments actually checked from those not checked.
9. When the layout changes, check the section "Separation of family branches and card order": the parents' sides at all generations, aligning a child under the parent or the middle of the pair, the integrity of married couples, the order of side relatives and ex-spouses, preservation of all parent links, and the acceptability of free space.

## Editing Details on the site (STORY-045)

Applies to the form that an editor opens in the panel of a person (code `web/details-edit.js`, `web/details-edit.css`; the switch `web/details-edit-flag.js` is off until the owner turns it on). Texts come from the translation system in PL, RU, EN and UK; the Polish string is the key.

1. **Entry.** The button "Edytuj" (accessible name "Edytuj szczegóły: <name>") sits in the bar of the panel, only in the family mode, only for an account the server says may edit, and only on the hosts of the site. A guest, a viewer and a page with the switch off see no button and load none of the editor code.
2. **One form, one save.** The form replaces the Details of that person in the same panel: the person's name, the language strip (PL, RU, EN, UK), then the fields patronymic, death place (city, region, country; hidden for a living person) and notes. One "Zapisz" saves only the fields that changed; "Anuluj" leaves. On a phone the form is full screen with its own bar at the top (Anuluj / Edycja / Zapisz) so the keyboard never covers it; on a desktop the bar is sticky at the bottom of the panel and shows "Niezapisane zmiany" only while the form is dirty.
3. **Marks and states of a field.** Every field in a language other than Polish carries one mark that is also a text, never a colour alone: "✓" current, "!" stale (the Polish text changed after this translation; the Polish text is shown beside it and "Potwierdź bez zmian" confirms it at once), "○" empty. A field with the Polish original shows it in a read-only box.
4. **Unsaved text is never lost silently.** Changing the language, switching to another person, closing the panel, Esc, the browser Back button, a switch of the view by the address and leaving the page with typed text first show the inline box "keep editing / discard / save and continue". Esc with a clean form closes; Esc in the box means keep editing. Back asks again and keeps the entry in the history.
5. **Conflict and errors.** When someone saved the same person first, a banner says so; fields the editor did not touch follow the server, typed fields stay, and a field changed on both sides shows the server text beside the typed one with "Use the current version". Saving again is an informed choice. When the server gives no usable current state, the only action is "Wczytaj aktualną wersję" (read it again, typed text stays), never a retry with the old version; when only the editor's own fields differ after a lost answer, a neutral note says the current version was loaded and asks to check and save again. When a language cannot be loaded, the fields of the old language are hidden, not shown as the new one. A lost session shows "Sesja wygasła" with a sign-in button, the typed text stays on the screen. Offline, switched off, too many requests and server errors each have their own text and a retry; a temporary error never removes the typed text.
6. **After a save** the panel is scrolled to the top, the status "Zapisano" is visible there (no second toast under the modal) and the focus returns to "Edytuj". On a phone the bar says "Edycja" and the heading is visually hidden (under 360 px the bar has no title and the heading shows it); a title never breaks inside a word. A 409 names the differing fields ("Różnią się: ...") and moves the focus to the first "Aktualna wersja" box. The mark "○" has a dark 2 px outline; the disabled "Zapisuję…" button stays dark green; fields are at most 36rem wide.
7. **Saving state.** During a save the button is disabled and says so; fields stay readable; the answer is announced in a polite live region and the focus returns to the heading or the first invalid field.

Sizes and limits (chosen by the developer, the owner has not yet agreed to the numbers; they live here, in `deploy.md` and in the tests only): patronymic 80, each part of the death place 120 and notes 5000 characters (counted in code points after CRLF becomes LF and the text is trimmed), the request 32768 bytes, 20 saves a minute for an account. A counter appears from 90 % of a limit. Single-line fields refuse a line break and a tab; control characters are refused; a Polish text with Cyrillic is refused. An empty field removes the value. Targets are at least 44x44 CSS px, input fields at least 48 px high with 16 px text; long words and long notes wrap and are never clipped; there is no horizontal scroll from 320 px wide to 1280 px, also at 844x390 where "Zapisz" stays reachable. Text is shown as plain text only, never as markup.

## Printed cards for the applique

A separate assignment and approval by the user of 25.11.2026. This is the design of a print project, not a replacement for the site design.

- The card resembles a shield whose outline is made of intertwined thorny ivy branches. The four approved variants contain a raven, a rose, a ring or a hanging clock on a chain. Distribute them randomly for variety, with no link to sex, marriage or living status; keep the assignment for reprinting.
- Photos are black and white, the original assignments and faces are kept. In the current kit photos are fitted whole, without a new crop. The frames may be prepared with an image generator; do not pass real photos to it. When there is no photo, leave a neutral placeholder.
- The long side is no more than about half of a playing card. The current print size is 30 x 42 mm, 36 places per A4 sheet (6 x 6); do not scale the finished PDF down when printing. The outer dashed line sets a simple cutting outline that does not follow every thorn.
- Captions in Polish, names and maiden names from confirmed data. Years are enough on the card; detailed dates and ambiguous clarifications are available in the instructions. Unknown information stays unknown; `...` is used only for confirmed living people.
- Each card gets a readable number inside the cut-out outline, the same in the PDF, the diagram and the assembly table; the number does not change the person's permanent ID. Captions, numbers, faces and decoration do not overlap.
- The diagram contains all people, confirmed relationships, generations, numbers and placement coordinates. The separation of maternal/paternal relatives and the alignment of a child are kept. For the current 62 cards, A1 landscape (841 x 594 mm) was chosen; the diagram is separate from the card sheets, and the child lines are drawn by hand.
- Before handing over, check that the cards are complete, that numbers and parents match, the page sizes and scale, and that there are no overlaps. Render and review the PDF; the check strip on the card sheets is 50 mm. Distinguish a render check from a physical test print.
- Print materials, data snapshots and previews containing family information stay out of Git. Export is done on explicit request, without automatic regeneration on every database update. Status and paths are in `sdlc.md`.

## Enhanced highlight of the direct line — STORY-017, 27.11.2026

At the user's direct clarification, the entire selected direct line uses a second card appearance: a dark surface, light name/dates and contrasting additional information. It applies to the selected person and each of their ancestors and descendants; side relatives keep the normal appearance. The origin colour strip and the original photo are kept, and no photo filters are applied. The selected person is additionally marked with a gold frame, and the keyboard focus remains separately distinguishable.

The corresponding parent links get an additional bright gradient with a dark outline over the previous lines. The accent is visible in the overview: the thickness compensates for the tree's zoom; on a very small mobile overview a limit applies so that the lines do not cover the cards. Clearing or changing the selection fully refreshes the style and gradients. Geometry, data, marriage/side links and the print design are not changed by this temporary state.
