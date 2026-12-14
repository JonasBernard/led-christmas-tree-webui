from gpiozero import SPIDevice, SourceMixin
from colorzero import Color, Hue
from statistics import mean
from time import sleep


# --- Color correction -------------------------------------------------------
# The web color picker works in sRGB: its values are gamma-encoded for a
# screen. The APA102 LEDs are linear: PWM duty cycle = light output. Sending
# sRGB values straight to the LEDs makes everything look washed out (mid
# values are far too bright, so orange turns yellow, pink turns white-ish).
# We therefore decode sRGB -> linear light before writing to the LEDs.
#
# WHITE_BALANCE scales each channel afterwards, because the green and blue
# dies are much brighter than the red one, so (1, 1, 1) looks cold/blue-green.
# Tune these by eye: pick #ffffff and lower G/B until white looks neutral,
# then check that #808080 still looks like a dim neutral white.
WHITE_BALANCE = (1.0, 0.75, 0.65)  # (r, g, b), each 0..1


def _srgb_to_linear(v):
    v = min(max(float(v), 0.0), 1.0)
    if v <= 0.04045:
        return v / 12.92
    return ((v + 0.055) / 1.055) ** 2.4


def _to_led(rgb):
    """Map an sRGB (r, g, b) tuple in 0..1 to corrected 8-bit LED values."""
    return [
        round(255 * _srgb_to_linear(v) * wb)
        for v, wb in zip(rgb, WHITE_BALANCE)
    ]


class Pixel:
    def __init__(self, parent, index):
        self.parent = parent
        self.index = index

    @property
    def value(self):
        return self.parent.value[self.index]

    @value.setter
    def value(self, value):
        new_parent_value = list(self.parent.value)
        new_parent_value[self.index] = value
        self.parent.value = tuple(new_parent_value)

    @property
    def color(self):
        return Color(*self.value)

    @color.setter
    def color(self, c):
        r, g, b = c
        self.value = (r, g, b)

    def on(self):
        self.value = (1, 1, 1)

    def off(self):
        self.value = (0, 0, 0)


class RGBXmasTree(SourceMixin, SPIDevice):
    def __init__(self, pixels=25, brightness=0.5, mosi_pin=12, clock_pin=25, *args, **kwargs):
        super(RGBXmasTree, self).__init__(mosi_pin=mosi_pin, clock_pin=clock_pin, *args, **kwargs)
        self._all = [Pixel(parent=self, index=i) for i in range(pixels)]
        self._value = [(0, 0, 0)] * pixels
        self.brightness = brightness
        self.off()

    def __len__(self):
        return len(self._all)

    def __getitem__(self, index):
        return self._all[index]

    def __iter__(self):
        return iter(self._all)

    @property
    def color(self):
        average_r = mean(pixel.color[0] for pixel in self)
        average_g = mean(pixel.color[1] for pixel in self)
        average_b = mean(pixel.color[2] for pixel in self)
        return Color(average_r, average_g, average_b)

    @color.setter
    def color(self, c):
        r, g, b = c
        self.value = ((r, g, b),) * len(self)

    @property
    def brightness(self):
        return self._brightness

    @brightness.setter
    def brightness(self, brightness):
        max_brightness = 31
        self._brightness_bits = int(brightness * max_brightness)
        self._brightness = brightness
        self.value = self.value

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, value):
        start_of_frame = [0]*4
        end_of_frame = [0]*5
                     # SSSBBBBB (start, brightness)
        brightness = 0b11100000 | self._brightness_bits
        # Only the bytes sent to the LEDs are corrected; self._value keeps the
        # original sRGB values so reading colors back (e.g. in the candle
        # effect) still matches what was set.
        pixels = [_to_led(p) for p in value]
        pixels = [[brightness, b, g, r] for r, g, b in pixels]
        pixels = [i for p in pixels for i in p]
        data = start_of_frame + pixels + end_of_frame
        self._spi.transfer(data)
        self._value = value

    def on(self):
        self.value = ((1, 1, 1),) * len(self)

    def off(self):
        self.value = ((0, 0, 0),) * len(self)

    def close(self):
        super(RGBXmasTree, self).close()


if __name__ == '__main__':
    tree = RGBXmasTree()
    
    tree.on()
