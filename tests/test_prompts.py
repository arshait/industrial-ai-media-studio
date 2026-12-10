"""Homework 1 prompt validation."""

import copy

import pytest

import hw1_prompts

REQUIRED_STYLES = [
    "Premium industrial product hero image", "Clean white studio product photography",
    "Dark cinematic industrial product photography", "Industrial automation control cabinet",
    "Smart manufacturing factory environment", "Industrial network infrastructure",
    "Blue futuristic technology background", "Rugged industrial environment",
    "Minimalist product catalogue image", "Industrial trade exhibition advertisement",
]


def test_the_ten_prompts_are_valid():
    config = hw1_prompts.load()
    prompts = hw1_prompts.validate(config)
    assert len(prompts) == 10
    assert [p["style"] for p in prompts] == REQUIRED_STYLES
    assert config["model"] == "Efficient-Large-Model/Sana_1600M_1024px_diffusers"


def test_every_prompt_describes_the_same_product():
    config = hw1_prompts.load()
    assert all(config["product"] in p["prompt"] for p in hw1_prompts.render(config))


@pytest.mark.parametrize("mutate, message", [
    (lambda c: c["prompts"].pop(), "need 10 prompts"),
    (lambda c: c["prompts"][1].update(id=c["prompts"][0]["id"]), "unique"),
    (lambda c: c["prompts"][1].update(prompt=c["prompts"][0]["prompt"]), "distinct"),
    (lambda c: c["prompts"][2].update(prompt="{product}, Siemens style"), "real brand"),
    (lambda c: c["prompts"][2].update(prompt="{product}, UL-listed and certified"), "certification"),
    (lambda c: c["prompts"][3].update(prompt="a switch on a table"), "shared product"),
    (lambda c: c.update(width=1000), "multiple of 32"),
    (lambda c: c["prompts"][4].update(id="Bad Name"), "file names"),
])
def test_validation_rejects_bad_sets(mutate, message):
    config = copy.deepcopy(hw1_prompts.load())
    mutate(config)
    with pytest.raises(ValueError, match=message):
        hw1_prompts.validate(config)
