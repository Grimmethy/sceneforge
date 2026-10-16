# Phone walkthrough, 2026-10-16: pigs-vs-goat scene through Split, Suggest and Regenerate

Four characters (three pigs and a goat) from the "Beating (village)" scene export, taken end to end as a person on a phone
would: split the image, ask Agent Manager for a prompt per sprite, regenerate each, save the results. The regenerated
images are in the PromptForge gallery and as new sprites (`parent` = the original).

Method limits: the browser window would not shrink, so the app ran in a 375px-wide iframe against the live :7439 server.
CSS and layout are real; touch events and the true phone height are not. A few repetitive steps (opening the editor for
sprites 2-4, re-sending a failed regenerate) were done with scripted clicks.

Outcome: all four regenerated and saved; Suggest got two of four wrong (see F20) and the negative prompts needed hand
correction. Total wall clock was dominated by queueing and model swaps, not by the work itself.


Method note: the browser window would not shrink (viewport stayed 1366), so SceneForge ran in a 375px-wide iframe on the live :7439 server. Layout/CSS is real; touch events and the full phone height are not.

## F1 Scenes tab is not usable on a phone [layout]
Three-column grid (backdrops | canvas | layers) does not collapse: the canvas is squeezed to a sliver and the hint text wraps one word per line, the "About" tab is clipped, page scrolls sideways. (Not in this task's path, but it is the landing tab.)

## F2 The split tool is buried under the generate form [navigation]
Sprites tab opens on the PromptForge generate form (about 12 fields). "Split an image into characters" is roughly three screens further down, with no jump link or tab. The task a phone user came for is the least reachable thing on the page.

## F3 After choosing a file, nothing on screen changes [feedback]
The filename appears next to the button, but the image itself is rendered BELOW a six-line hint paragraph, so on a phone it is off-screen. No scroll-to, no thumbnail near the buttons. Easy to think nothing happened.

## F4 Find people worked, but the result is hard to judge on a phone [layout]
It found 4 boxes (3 pigs, 1 goat) and a status line said "finding people (a minute or two, on the CPU)" so the wait was explained. But the canvas is ~347px wide, the boxes are ~60px, and the goat box overlaps pig 3's box. A phone user cannot tell if the boxes are right without zooming, and there is no zoom.

## F5 Box editing has no touch support [input]
split.js uses mousedown/mousemove/mouseup only (no pointer or touch events, no touch-action:none on the canvas). On a real phone a finger drag on the canvas scrolls the page instead of drawing or resizing a box, so correcting a bad box (this one has two) is not possible. The draggable-box feature I shipped yesterday is mouse only. I could not test touch from here; this is from the code.

## F6 Status text contradicts the feature [copy]
After Find people the status says "move and resize by deleting and redrawing a box", but boxes can now be dragged and resized (PR #14). The message was never updated. (#stage and #edCanvas set touch-action:none; #splitCanvas does not, confirming F5.)

## F7 Preview cards: tall, one per row, "Save" is at the very bottom [layout]
Preview split took a couple of minutes (status line explained it) and scrolled to the cards on its own, which was good. But each card is a full-width ~420px tile, so four characters is about five screens, and "Save selected as sprites" sits under the LAST card. Nothing on screen says how many were found or where the Save button is.

## F8 Cards are named pigs-vs-goat-1..4; you cannot tell which is the goat without scrolling [naming]
Default names are the file name plus a number in box order. The goat is not recognisable from its name, and renaming means tapping four tiny inputs on a phone.

## F9 The goat came out without its horns and with a stray fragment [quality]
Card 3 is the goat lying down: the horns are missing and a loose bit of something floats above the head (pig 3's arm/trim). No hint that a card is poor, no way to fix it from the preview. This is exactly what Regenerate is for, but nothing links the two.

## F10 After Save, no confirmation where you are looking [feedback]
Tapping "Save selected as sprites" makes the preview vanish and drops you in the middle of the sprite library. Nothing on screen says "4 saved". I confirmed through the API that all four exist. The library is 73 cards and the page is about 41,000px tall on a phone; there is no search, filter or "new" marker, so finding the four just-saved sprites means scrolling (they were newest-first, about 1,900px down, which was lucky).

## F11 BUG (mine, from PR #15/#16): the Regenerate panel is always open [bug]
Opening Edit on any sprite shows the whole Regenerate panel immediately, including an empty "name for the new sprite / Save as new sprite / Discard" block. Cause: the `hidden` attribute loses to `.bar{display:flex}` (and to the inline display:flex on #rgOut); the stylesheet has no global [hidden]{display:none}. On a phone the panel pushes the sprite canvas ~700px below the toolbar.

## F12 Editor on a phone: the sprite is below ~1.5 screens of controls [layout]
Editor header wraps to 4 rows of buttons, then the (always-open, see F11) Regenerate panel, then Tool row, then finally the canvas. You never see the sprite you are editing next to the buttons that act on it.

## F13 Library card text sits under its image, so it reads like the next image's header [layout]
On a phone the card name + Edit/Rename/Delete row looks like it belongs to the picture BELOW it (cards have no visible gap). Tapped Edit under "pigs-vs-goat-1" and had to check which sprite opened.

## F14 SETUP GAP: Suggest prompt sat at "looking at the sprite..." for 5+ minutes, then I found why [setup]
The two new task sources were registered but switched OFF in the dashboard Job List (AGENT_MANAGER_TASK_SOURCES is an allowlist; no character_* source is on, including the older interview ones). So nothing ever picked the request up and the panel gave no hint: it just keeps saying "Agent Manager is looking at the sprite…". I enabled the two sources by hand (each toggle restarts the pipeline). Needs: docs/enablement step, and the panel should say "waiting for Agent Manager" with an age after ~30 s.

## F15 One Suggest = about 25 minutes of wall clock, mostly model loading [speed]
Once the sources were enabled, the vision step ran 4 Ollama calls (plan + implement, twice) and EVERY call re-loaded the 8B vision model (loadMs 72-88 s each, ~5 min of pure loading) because the other worker lane keeps swapping the single Ollama slot between models. The describe text itself took seconds. The writer step then swaps in the 27B again.

## F16 A 10-25 minute operation is tied to an open editor and a live page [state]
The Suggest request id lives only in the open editor's JS. Close the editor, lock the phone, switch app or reload, and the result is orphaned: the CharacterForge job keeps running but nothing in the UI can reach it. I worked around it by giving each sprite its own browser tab. A phone user cannot.

## F17 Chrome tab setup: editor opens before the sprite list has loaded [minor]
openEditor() throws "Cannot read properties of undefined (reading 'name')" if called before the asset list has loaded (hit it when opening an editor right after page load). A person tapping fast on a slow connection can hit the same.

## F18 Interactive requests wait behind background work [queue]
A person waiting at a button had their request queued behind the pipeline's background tasks. Cause: Agent Manager creates a task for a source only when fewer in-flight tasks than there are worker lanes (2) have an equal or better priority number; arch_* tasks are overridden to priorities 2-5 on this install, so my premium sources at 12 (then 9) were never asked to generate. Fixed live by setting both sources to priority 1 in the Job List (owner: "these tasks are at the direct request of the user and should have premium priority"). Even so, a task is only created when a worker finishes its current task, and one arch_discovery task makes many 30-90 s model calls, so a request can still wait ~10 minutes. The panel just says "Agent Manager is looking at the sprite…" the whole time (see F14).
Note: my earlier explanation to the owner (adhoc at 10) was wrong; adhoc is overridden to 40 on this install. The blockers were arch_* tasks.

## F19 The suggested NEGATIVE prompt is invisible and can fight the sprite [quality]
The writer returned a negative list that includes "watercolor" and "photorealistic, 3d render" for a watercolor sprite; and its positive prompt ended "illustrative style, flat shading" instead of the watercolor finish the instructions ask for. The panel fills only the positive box and silently sends the negative (suggestNeg), so the user cannot see or edit it. Fix: show the negative in an editable field, and tell the writer never to negate the sprite's own style.

## Timing after the model fix (resident vision-capable model, no swaps)
Calls dropped from 70-110 s load + seconds of work to ~1 ms load + 26-47 s per call. First request done 3 hours after click (mostly the queue stall F14/F18 and the swap thrash); the three queued behind it finished describe within ~10 min of the pipeline restart.

## F20 MAJOR: Suggest got species/content wrong on two of four, and the user cannot see why [accuracy + visibility]
- Sprite 4 (pig 3): the split box also caught the goat lying across him, so the cut-out was a pig with a goat's horns/body on top. The describer read it as "a pink lanky rabbit", named it "Pink Hare Errand-Runner", and wrote a rabbit prompt with a rabbit-ears negative. Feeding that to Regenerate would have produced a rabbit.
- Sprite 3 (goat): the horns went to sprite 4's box, so the goat sprite has none and the prompt never mentions horns.
- The negative prompts are applied silently and one of them is actively harmful: the goat's negative says "large horns, spiral horns" (the goat has huge spiral horns); sprite 4's says "no rabbit ears" (CLIP does not read "no"); sprite 1's says "watercolor" (it is a watercolor). The panel shows ONLY the positive prompt, so a phone user cannot see or fix any of this.
- Splitting errors (F9) flow straight into the description, and nothing between Split and Regenerate shows the user that a sprite is wrong.
What I did as the "human": rewrote prompt 4 to a solo pig, added the goat's horns by hand, and replaced the three bad negatives. Needs: an editable negative field, and a "does this match what you see?" cue (show the sprite beside the suggestion).

## F21 BUG (PromptForge): regenerating several sprites at once fails with "Connection refused" [race]
I pressed Regenerate in four tabs within seconds while ComfyUI was cold. Job 1 started ComfyUI and waited; jobs 2-4 saw an already-live GPU session, skipped the readiness wait, and tried to upload to ComfyUI before it was listening: instant "urlopen error [Errno 111] Connection refused" in the panel. Retrying after ComfyUI was up worked. A phone user with two tabs (or a double tap) hits this.

## F22 The GPU rule broke again mid-run [infra]
The pipeline's resident 27B (18.7 GB) was back on the card during the regeneration; ComfyUI had 3.8 GB, so the first image took 430 s (about 45 s on a clear card). The owner saw the worker tab "idle on Qwen" while no image was being made. I evicted it with `ollama stop` (nothing of the pipeline's was in flight). The PromptForge GPU session says it evicts the pipeline's model but the pipeline loads it back during the session. Same failure as the earlier cold-start failures.

## Status after the first fix pass (branch ui-phone-pass-1)
Fixed and checked in a real browser at 375px: F1 (Scenes stacks to one column, nav and header wrap, no sideways scroll), F2 (a
Generate / Split an image / Library bar at the top of Sprites), F3 (the split canvas scrolls into view when a file is loaded),
F4 (a Zoom/Fit button), F5 (pointer events plus an "Edit boxes" switch on touch devices; a finger drag scrolls the page unless it is
on, and a finger has a 24px grab distance), F6 (status copy), F7 (two-column preview, "N of M selected", Save bar pinned to the bottom),
F10 (a "saved" toast with Show, a "new" tag and ring on fresh sprites, a library name filter), F13 (card borders and a separate
caption band), F17 (openEditor loads the library if it is empty). Also: the generate form no longer overflows at phone width, and
errors now show in the header status line and the split status in red instead of alert() (alerts froze the browser twice).
Still open (pass 2): F8 default names, F9/F20 show the sprite beside its suggestion, F12 editor toolbar, F14 wait-state text, F16
persist a pending suggestion.

## Status after the second fix pass (branch ui-phone-pass-2)
Fixed and checked in a real browser at 375px (against a fake CharacterForge for the suggestion states): F12 (the editor opens with
title, Save, Close and Regenerate on the first row, the tools as one scrolling row, and the whole sprite on screen; the Regenerate
panel sits below the sprite and scrolls into view when opened), F14 (the suggestion shows how long it has waited, and after 90 s on
one step says what to check: Agent Manager running, the two CharacterForge sources ticked in the Job List), F16 (the request id is
kept in localStorage per sprite for 24 h: closing the editor, switching sprites or reloading no longer loses it, and reopening the
panel resumes it), F9/F20 (the sprite thumbnail sits next to the suggestion with a "What it saw" box holding the description, so a
wrong description like "rabbit" is visible at once), F8 (preview cards carry the same colour and "box N" tag as the box on the canvas,
so you can tell which card is which). Also: switching to another sprite's editor now resets the panel (nothing typed for the previous
sprite leaks into the next). The card colours (F8) were only checked as logic, not rendered in the browser. All 22 friction items now
have a fix or a filed follow-up.

## F24 (found by the owner on a real phone, 2026-10-16): "Failed to fetch" on Find people
Find people is one request that runs 1-2 minutes. Switching to another app lets the phone put the tab in the background and cut the
connection, which the page reports as "Failed to fetch"; waiting on the tab let it finish. Reproduced nothing on the network path (a
23 MB upload through the tailnet address returned 200 in 8 s), so the cause was the long single request. Fixed (branch
fix-phone-background-jobs): Auto-detect, Find people and Preview split now run as server-side jobs (?async=1, GET /api/work/<id>); the
page polls with short requests, retries through dropped connections, resumes when the tab returns, and re-attaches after a reload
(a finished preview comes straight back; finished boxes are restored when the same image is chosen again).
