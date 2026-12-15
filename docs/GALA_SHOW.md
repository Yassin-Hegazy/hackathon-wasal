# WASL on the projector

Play [WASL_gala.mp4](../web/media/WASL_gala.mp4) from local storage. The film runs 1 minute 16 seconds at 1920 × 1080, H.264, 60 frames per second. It is silent for live narration. Use full screen. The ending fades to the same dark blue as the app header.

## Five-minute running order

| Clock | Lead | Cue |
|---|---|---|
| 0:00–0:10 | Host | Introduce the team and start the video. |
| 0:10–1:26 | Host | Speak over the film using the short lines below. |
| 1:26–2:15 | Mapping | Show how buildings, heat and routes become travel times. Explain the two unseen camera checks. |
| 2:15–3:10 | Design | Show the one-way streets, five-van design, dock and how the queue changed. |
| 3:10–4:25 | Costs | Show the forecast range, funding gap, unknowns and three-month pilot. |
| 4:25–4:40 | Host | Close and leave the contact slide up. |
| 4:40–5:00 | All | Reserve for slide changes and handoffs. |

## Suggested live lines, timed from the start of the film

**0:00** — “This is El-Narges on South 90th Street in New Cairo. You can see the station from the road. But how easily can people get there from home?”

**0:12** — “In our model, one commuter in five can get there in fifteen minutes. In the midday heat, it falls to one in eight.”

**0:22** — “Watch the homes turn teal. One accessible shuttle loop reaches farther into the neighbourhood. A scooter dock connects another group of homes to the north.”

**0:34** — “Change the budget from two million to five million Egyptian pounds and the forecast rises from 216 to 458 additional daily riders.”

**0:42** — “What if the last van arrives full? We replayed a thousand mornings. With regular service, protecting seats for people already waiting ahead cut long waits from eleven percent to about three.”

**0:52** — “Now zoom out. We can screen twelve stations with the same method.”

**0:58** — “At Narges, that could mean about 138 fewer cars a day. Start with three vans. Count who boards, who waits, and who actually switches to rail. Then decide whether to expand.”

## Keep the slides consistent

- The morning measure includes 19.5% today and 30.8% with the plan. Midday wheelchair reach moves from 1.4% to 3.1%. The percentages are modelled.
- EGP 5M funds one 4.1 km loop, five accessible vans, six stops, one dock, 24 scooters and 1.1 km of protected lane. The street crossing and green lane in the 3D scene illustrate a separate concept. The team has checked the loop on satellite imagery. Kerb access needs fieldwork.
- The model adds 458 daily rail riders. The middle 90% of 50 behaviour scenarios spans 227–604. The Narges estimate in the line scan is 449 because homes are assigned to their nearest station. The search cannot certify the global optimum over all possible street designs.
- The project needs operating support. New rail fares cover roughly 62% of annual expenses. The 3-month trial costs about EGP 765,000, with three peak-hour vans and four stops. The go/no-go threshold is 108 **additional daily rail riders**. Compare with the baseline. Counting van boardings alone cannot establish this.
- The [queue replay](SHUTTLE_REPLAY.md) and [alternative dock](DOCK_PILOT.md) are separate pilot questions. Even with the controller, uneven service leaves more people in line at closing. The alternative dock forecasts about three more riders than the app shows. Check both sites before changing the map.
- Treat the station as an illustration. On unseen frames its mean outline error was about 1.8% of image width. That error measures projected fit. It cannot establish survey accuracy.

## Re-record

Serve `web` locally on port 8770, with Chrome and Playwright installed. Set `FFMPEG` to an FFmpeg executable with libx264 and drawtext. The edit script uses Windows Segoe UI fonts. Run from the repository root.

```sh
node tools/gala.cjs proof
node tools/gala.cjs film
python tools/gala_edit.py
```

The recorder drives the actual app at fixed animation times. The first twelve and last eighteen seconds use the [station flight](../web/media/gala_flythrough.mp4). The middle 46 seconds capture the application. Transitions and titles are applied only in the edit. For the live demonstration, open the original index page, press S to start, and advance with the right arrow.
