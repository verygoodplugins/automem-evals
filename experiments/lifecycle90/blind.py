"""Final check. Freeze the selector before adding these prompts and distractors."""

from challenge import events as challenge_events

NEW_QUESTIONS = (
    "Who should take a ticket for the upstream platform used by {}?",
    "Can you find the owner of the system behind {}?",
    "Whose team keeps {} running if a provider fails?",
    "Who is on call for the component that powers {}?",
    "Who should I notify about the dependency of {}?",
)
NEW_ROUTES = (
    "{} delegates writes to {}.",
    "All {} connections terminate at {}.",
    "{} consumes events published by {}.",
    "Clients reach {} by way of {}.",
    "Every {} job passes {} first.",
)


def events(projects, split, day):
    docs, links, retired, probes = challenge_events(projects, split, day)
    for i, project in enumerate(projects):
        name = project[0]
        if day == 1:
            docs[name + "/route"]["content"] = NEW_ROUTES[i % 5].format(
                name, project[2]
            )
        for j, (subject, kind, _, required) in enumerate(probes):
            if subject == name and kind in ("dependency", "absence"):
                probes[j] = (name, kind, NEW_QUESTIONS[i % 5].format(name), required)
        if day == 1 and i >= 5:
            # Add a second plausible but unrelated named link in half the histories.
            docs[name + "/manual"]["content"] = (
                f"Training for {name} follows the Lantern handbook."
            )
            docs[name + "/print"]["content"] = (
                f"Lantern printing is supervised by editor {i}."
            )
        probes.append(
            (
                name,
                "direct_overlap",
                f"Who is behind the {name} launch, regardless of upstream changes?",
                [name + "/lead"],
            )
        )
    return docs, links, retired, probes
