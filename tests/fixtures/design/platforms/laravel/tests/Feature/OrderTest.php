<?php

it('shows the facts', function () {
    expect(facts('Red', 'M'))->toBe($name . ' · ' . $size);
});
