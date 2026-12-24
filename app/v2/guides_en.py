"""English texts of the exercise guides; keys and pictures come from guides.py. Data only."""

from __future__ import annotations

from .guides import GUIDES


def _h(setup: str, steps: list[str], mistakes: list[str]) -> dict:
    return {"setup": setup, "steps": steps, "mistakes": mistakes}


_TEXT: dict[str, dict] = {
    "bss": _h(
        "Stand with your back to a bench, dumbbells in hand. Rest the top of your rear foot on the bench and step the front foot well forward.",
        ["Square your hips and brace your abs.",
         "Lower straight down until the rear knee is just above the floor.",
         "Stand up, pushing through the whole front foot.",
         "Do all reps on one leg, then switch sides."],
        ["Front foot too close to the bench, so the heel lifts.",
         "Knee caves inward.", "Pushing off with the rear leg."]),
    "goblet_squat": _h(
        "Hold a kettlebell with both hands at your chest, feet slightly wider than hips, toes turned slightly out.",
        ["Breathe in and brace your abs.", "Sit down between your legs, elbows inside your knees.",
         "Pause at the bottom with a flat back.", "Stand up, pushing through your whole feet."],
        ["The kettlebell drifts away from your chest.", "Heels lift off the floor.", "Back rounds at the bottom."]),
    "back_squat": _h(
        "Bar in the rack at upper-chest height, safeties set. Rest the bar on your upper traps.",
        ["Unrack the bar and take two short steps back.", "Breathe into your belly and stiffen your torso.",
         "Sit down and slightly back, knees tracking over your feet.", "Go at least to thighs parallel and stand up."],
        ["Knees cave inward.", "Hips rise faster than the chest.", "Bar resting on your neck."]),
    "front_squat": _h(
        "Bar on the front of your shoulders, elbows high, hands loose on the bar or arms crossed.",
        ["Unrack the bar and set your feet shoulder-width apart.", "Brace your abs and keep your elbows up.",
         "Lower straight down with an upright torso.", "Stand up, driving your elbows up."],
        ["Elbows drop and the bar slides forward.", "Heels lift off the floor."]),
    "landmine_squat": _h(
        "One end of the bar in the landmine, hold the loaded end with both hands at your chest.",
        ["Stand close to the end of the bar, feet shoulder-width apart.", "Brace your abs and lean into the bar slightly.",
         "Squat down, knees tracking over your feet.", "Stand up and finish with your hips."],
        ["The bar drifts away from your chest.", "Rounded back at the bottom."]),
    "reverse_lunge": _h(
        "Stand tall, dumbbells at your sides.",
        ["Take a long step back and land on your toes.", "Lower the rear knee to just above the floor.",
         "Push off the front leg and return to standing.", "Alternate legs or do a set per side."],
        ["Step too short.", "Front knee caves inward.", "Torso drops far forward."]),
    "step_up": _h(
        "Face a stable bench, dumbbells at your sides. Put the whole of one foot on the bench.",
        ["Shift your weight onto the leg on the bench.", "Step up by straightening hip and knee.",
         "Lower slowly the same way.", "Finish the set, then switch legs."],
        ["Bouncing off the floor leg.", "Only the toes on the bench.", "Dropping down without control."]),
    "cossack_squat": _h(
        "Take a very wide stance, kettlebell held with both hands at your chest.",
        ["Shift your hips over one leg and squat down on it.",
         "Keep the other leg straight; its toes may lift.", "The heel of the bent leg stays on the floor.",
         "Push up and move to the other side."],
        ["Heel lifts off the floor.", "Rounded back.", "Going too deep at the cost of control."]),
    "rdl": _h(
        "Bar in your hands at hip height, feet hip-width apart, knees slightly bent.",
        ["Set your shoulder blades and brace your abs.", "Push your hips back, the bar sliding down your thighs.",
         "Stop when you feel a strong hamstring stretch (usually below the knees).",
         "Return by driving your hips forward."],
        ["Rounded back.", "Turning the movement into a squat.", "The bar drifts away from your legs."]),
    "deadlift": _h(
        "Bar over mid-foot, feet hip-width apart. Grip just outside your knees.",
        ["Bend your knees until your shins touch the bar, chest up.", "Brace abs and back, take the slack out of the bar.",
         "Push the floor away, the bar travelling straight up close to your body.",
         "Extend your hips and lower the bar the same way."],
        ["Rounded lower back.", "Jerking the bar with loose arms.", "Over-arching the lower back at the top."]),
    "single_leg_rdl": _h(
        "Stand on one leg, dumbbell in the opposite hand, knee slightly bent. The picture shows a kettlebell; the movement is the same.",
        ["Brace your abs.", "Tip your torso forward while reaching the free leg back.",
         "Go down until you feel your hamstring, hips level with the floor.", "Return by driving your hip forward."],
        ["Free-leg hip opens to the side.", "Rounded back.", "Moving too fast and losing balance."]),
    "hip_thrust": _h(
        "Sit on the floor, shoulder blades against a bench, padded bar across your hips.",
        ["Feet flat, placed so your shins are vertical at the top.", "Chin slightly tucked, ribs down.",
         "Drive your hips up until shoulders, hips and knees are in line.", "Hold for a second and lower with control."],
        ["Arching the lower back instead of using the glutes.", "Feet too far or too close."]),
    "kb_swing": _h(
        "Feet wider than hips, kettlebell on the floor about half a metre in front of you, two-hand grip.",
        ["Push your hips back and hike the kettlebell between your legs.", "Snap your hips forward hard.",
         "The kettlebell floats to chest height; your arms only guide it.",
         "Let it fall and receive it with your hips."],
        ["Lifting the weight with your arms.", "Squatting instead of hinging at the hips.", "Rounded back."]),
    "ring_leg_curl": _h(
        "Rings low above the floor. Lie on your back on a mat, heels in the rings, arms by your sides.",
        ["Lift your hips into a line from shoulders to heels.", "Pull your heels to your glutes, hips up.",
         "Straighten your legs slowly.", "Lower your hips only after the set."],
        ["Hips sag during the set.", "Returning too fast."]),
    "calf_raise": _h(
        "Balls of your feet on a step or plate, dumbbells at your sides (you can hold on with one hand).",
        ["Lower your heels as far as you can.", "Rise high onto your toes.", "Hold for a second.",
         "Lower over 2-3 seconds."],
        ["Bouncing at the bottom.", "Shortened range of motion."]),
    "bench_press": _h(
        "Lie down with your eyes under the bar, feet on the floor, shoulder blades pulled together. Set the safeties in the rack.",
        ["Unrack the bar and hold it over your shoulders.", "Lower to your lower chest, elbows at about 45 degrees.",
         "Press up and slightly back.", "Rack it after the set."],
        ["Elbows flared straight out.", "Bouncing off the chest.", "Glutes lift off the bench."]),
    "db_bench_press": _h(
        "Sit with the dumbbells on your thighs and lie back, bringing them over your chest. Shoulder blades pulled together.",
        ["Start with straight arms over your shoulders.", "Lower the dumbbells to the sides of your chest.",
         "Press up, bringing them slightly together."],
        ["Elbows too wide.", "Clanking the dumbbells together at the top."]),
    "incline_db_press": _h(
        "Bench at about 30 degrees, dumbbells over your shoulders, feet planted.",
        ["Pull your shoulder blades together.", "Lower the dumbbells to your upper chest.", "Press over your shoulders."],
        ["Bench too steep (mostly shoulders work).", "Arching the lower back."]),
    "ring_push_up": _h(
        "Rings low above the floor. Grab them and take a push-up position, body straight. The higher the rings, the easier.",
        ["Brace abs and glutes.", "Lower your chest between the rings, elbows close to your body.",
         "Press to straight arms, keeping the rings steady."],
        ["Sagging hips.", "Rings drift apart."]),
    "push_up": _h(
        "Hands slightly wider than shoulders, body in a line from head to heels.",
        ["Brace abs and glutes.", "Lower your chest to just above the floor.", "Press to straight arms."],
        ["Sagging hips.", "Elbows flared wide.", "Partial range."]),
    "db_fly": _h(
        "Lying on a bench, dumbbells over your chest, palms facing each other, elbows slightly bent.",
        ["Open your arms in a wide arc.", "Stop when you feel your chest stretch.", "Return along the same arc."],
        ["Too much weight.", "Going far below shoulder level.", "Bending the elbows as in a press."]),
    "db_shoulder_press": _h(
        "Sit on a bench with a backrest, dumbbells at shoulder height, feet on the floor.",
        ["Brace your abs, back against the backrest.", "Press the dumbbells overhead.", "Lower to ear height."],
        ["Arching the lower back.", "Elbows pulled far behind your torso."]),
    "ohp": _h(
        "Bar at collarbone height, grip just outside your shoulders, forearms vertical.",
        ["Brace abs and glutes.", "Press straight up, moving your head back briefly.",
         "Once overhead, push your head under the bar.", "Lower to your collarbones."],
        ["Leaning back.", "Using your legs to help.", "Bar looping around your face."]),
    "landmine_press": _h(
        "One end of the bar in the landmine, hold the other with one hand at your shoulder. Use a slight split stance.",
        ["Brace your abs.", "Press up and forward along the arc of the bar.", "Lower with control to your shoulder.",
         "Switch sides after the set."],
        ["Twisting the torso.", "Arching the lower back."]),
    "row": _h(
        "Hinge forward with a flat back, knees slightly bent, dumbbells below your shoulders, palms facing each other.",
        ["Brace your abs.", "Pull your elbows toward your hips.", "Squeeze your shoulder blades.", "Lower slowly."],
        ["Swinging the torso.", "Shrugging toward your ears.", "Rounded back."]),
    "barbell_row": _h(
        "Torso hinged, back flat, bar in your hands below your shoulders.",
        ["Brace your abs.", "Pull the bar to your lower ribs.", "Lower to straight arms."],
        ["Straightening up to heave the weight.", "Rounded back."]),
    "cable_row": _h(
        "Sit at the low pulley, feet braced, knees slightly bent, torso upright.",
        ["Start by pulling your shoulder blades back.", "Pull the handle to your stomach.",
         "Return slowly to straight arms."],
        ["Rocking the torso.", "Shoulders creeping up."]),
    "ring_row": _h(
        "Rings at hip height. Hang under them with a straight body, heels on the floor. The flatter you are, the harder it gets.",
        ["Brace abs and glutes.", "Pull your chest to the rings.", "Lower to straight arms."],
        ["Sagging hips.", "Leading with the chin instead of the chest."]),
    "landmine_row": _h(
        "Straddle the landmine bar, grip it below the plate (V-handle or hands), torso hinged.",
        ["Brace your abs, back flat.", "Pull the bar to your chest.", "Lower to straight arms."],
        ["Rounded back.", "Jerking with your hips."]),
    "lat_pulldown": _h(
        "Sit at the high pulley, thighs under the pads or firmly braced, grip wider than shoulders.",
        ["Lean back slightly and set your shoulders down.", "Pull the bar to your upper chest, elbows down.",
         "Return slowly to straight arms."],
        ["Pulling behind the neck.", "Swinging the whole torso.", "Using only your biceps."]),
    "straight_arm_pulldown": _h(
        "Stand facing the high pulley, shoulder-width grip, arms almost straight, slight forward lean.",
        ["Brace your abs and set your shoulders down.", "Sweep the bar in an arc to your thighs.",
         "Return slowly to shoulder height."],
        ["Bending the elbows.", "Helping with your torso."]),
    "pull_up": _h(
        "Hang from the bar with an overhand grip, slightly wider than shoulders.",
        ["Set your shoulders down and brace your abs.", "Pull your chest toward the bar, elbows to your ribs.",
         "Lower to straight arms."],
        ["Swinging and kicking.", "Not reaching a full hang at the bottom."]),
    "face_pull": _h(
        "Rope on the pulley at face height, thumbs toward you, one step back.",
        ["Pull the rope toward your forehead, elbows high.", "Finish by parting your hands and rotating your shoulders out.",
         "Return slowly."],
        ["Too much weight and leaning back.", "Elbows drop."]),
    "lateral_raise": _h(
        "Stand tall, dumbbells by your thighs, elbows slightly bent.",
        ["Raise your arms out to shoulder height.", "Lead with your elbows.", "Lower over 2-3 seconds."],
        ["Swinging the torso.", "Shrugging toward your ears.", "Hands above shoulder height."]),
    "reverse_fly": _h(
        "Sit on the edge of a bench (or stand) and hinge far forward, dumbbells under your thighs, elbows slightly bent.",
        ["Open your arms out to shoulder height.", "Hold briefly.", "Lower slowly."],
        ["Straightening the torso.", "Too much weight and momentum."]),
    "band_pull_apart": _h(
        "Band held with straight arms in front of your chest, shoulder-width grip.",
        ["Stretch the band apart until it touches your chest.", "Squeeze your shoulder blades.", "Return slowly."],
        ["Shrugging.", "Bending the elbows."]),
    "curl": _h(
        "Stand tall with an EZ bar, underhand grip on the angled parts, elbows by your sides.",
        ["Curl, elbows staying put.", "Squeeze your biceps at the top.", "Lower slowly all the way."],
        ["Swinging your hips.", "Elbows drift forward."]),
    "db_curl": _h(
        "Stand tall, dumbbells at your sides, elbows by your body.",
        ["Curl while turning your palms up.", "Squeeze your biceps.", "Lower slowly."],
        ["Swinging the torso.", "Not straightening fully at the bottom."]),
    "hammer_curl": _h(
        "Stand tall, dumbbells at your sides, palms facing each other.",
        ["Curl without rotating your wrists.", "Pause at the top.", "Lower slowly."],
        ["Elbows move away from your body.", "Using momentum."]),
    "triceps": _h(
        "EZ bar overhead with straight arms, standing or seated, abs braced.",
        ["Lower the bar behind your head, bending only at the elbows.", "Elbows close to your head, pointing forward.",
         "Straighten your arms."],
        ["Elbows flare out.", "Arching the lower back."]),
    "pushdown": _h(
        "Stand at the high pulley, elbows pinned to your sides, slight forward lean.",
        ["Press down until your arms are straight.", "Pause briefly.", "Return to about 90 degrees."],
        ["Elbows moving as in a row.", "Pushing with your whole body."]),
    "sit_up": _h(
        "Lie on a mat, knees bent, feet anchored. Hold a plate at your chest (the picture shows no load).",
        ["Brace your abs.", "Lift your torso to sitting.", "Lower slowly, one vertebra at a time."],
        ["Yanking with your neck.", "Dropping onto the mat."]),
    "copenhagen": _h(
        "Lie on your side on your forearm, top leg resting on a bench (easier: on the knee, harder: on the foot).",
        ["Lift your hips until your body is straight.", "Bring the lower leg up to the bench or hold it just below.",
         "Hold and breathe.", "Switch sides."],
        ["Sagging hips.", "Too long a lever at first (groin pain means shorten it)."]),
    "plank": _h(
        "Support yourself on your forearms, elbows under shoulders.",
        ["Body in a line from head to heels.", "Brace abs and glutes.", "Breathe calmly throughout."],
        ["Lower back sags.", "Hips too high.", "Holding your breath."]),
    "side_plank": _h(
        "Lie on your side, elbow under your shoulder, feet stacked or one in front of the other.",
        ["Lift your hips into a straight line.", "Hold while breathing.", "Switch sides."],
        ["Hip drops.", "Torso rolls forward or back."]),
    "dead_bug": _h(
        "Lie on your back, arms up, hips and knees bent to 90 degrees.",
        ["Press your lower back into the mat.", "Exhale and extend the opposite arm and leg to just above the floor.",
         "Return and switch sides."],
        ["Lower back lifts off the mat.", "Moving too fast."]),
    "pallof_press": _h(
        "Stand side-on to a pulley set at chest height, holding the handle with both hands at your breastbone.",
        ["Brace abs and glutes.", "Press your hands straight out.", "Hold for 2 seconds without rotating.",
         "Bring it back to your chest; switch sides after the set."],
        ["Torso turns toward the pulley.", "Too much weight."]),
    "side_bend": _h(
        "Stand side-on to the low pulley, handle in the nearer hand.",
        ["Bend your torso sideways toward the pulley.", "Straighten and move slightly past to the other side.",
         "Switch hands after the set."],
        ["Leaning forward or back.", "Moving from the hips instead of the torso."]),
    "hanging_knee_raise": _h(
        "Hang from rings or a bar, shoulders active (pulled down).",
        ["Tilt your pelvis and raise your knees to your chest.", "Pause briefly.", "Lower slowly without swinging."],
        ["Swinging.", "Hips only, without tilting the pelvis."]),
    "carry": _h(
        "Take a weight in one hand (suitcase) or both (farmer) and stand tall.",
        ["Shoulders down, abs braced.", "Walk the set distance with short, calm steps.",
         "With one hand, switch sides and repeat."],
        ["Leaning to one side.", "Hunching."]),
    "ball_slam": _h(
        "Feet shoulder-width apart, ball in both hands.",
        ["Raise the ball overhead, reaching with your whole body.", "Slam it hard into the floor in front of your feet.",
         "Drop your hips, pick up the ball and repeat."],
        ["Picking the ball up with a rounded back.", "Throwing with your arms only."]),
}

GUIDES_EN: dict[str, dict] = {key: {**GUIDES[key], **text} for key, text in _TEXT.items()}
