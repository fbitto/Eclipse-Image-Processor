"""L7.12 optional Nikon RGGB partial-phase measurements, using rawpy in the acquisition environment."""
import argparse
import csv
import hashlib
from pathlib import Path

import cv2
import numpy as np
from scipy.optimize import least_squares


def arcs(green, before, fraction):
    """Fit the two limbs of a horizontally opening crescent on a half-scale linear green image."""
    h, w = green.shape
    image = cv2.GaussianBlur(green, (5, 5), 1)
    peak = np.percentile(image, 99.95)
    if not np.isfinite(peak) or peak < 40:
        raise ValueError('Insufficient signal in partial phase')
    threshold = fraction*peak
    contours, _ = cv2.findContours((image > threshold).astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contour = max(contours, key=cv2.contourArea)
    x, y, width, height = cv2.boundingRect(contour)
    if not (x and y and x+width < w and y+height < h and height >= 150):
        raise ValueError('Need a complete, well resolved partial crescent')
    island = np.zeros_like(green, np.uint8)
    cv2.drawContours(island, [contour], 0, 1, -1)
    # Omit the tips where the two edges meet.
    rows = np.arange(y+round(height*.13), y+round(height*.87))
    left = island[rows].argmax(axis=1)
    right = w-1-island[rows, ::-1].argmax(axis=1)
    ok = right-left >= 7
    if ok.sum() < 100:
        raise ValueError('Insufficient separation between the two limbs')
    rows = rows[ok]

    def fit(cols, direction):
        cols = cols[ok]
        high, low = image[rows, cols], image[rows, cols+direction]
        xx = 2*(cols+direction*(high-threshold)/(high-low))+.5
        yy = 2*rows+.5

        def residual(q):
            return np.hypot(xx-q[0], yy-q[1])-q[2]

        side = 1 if before else -1
        result = least_squares(residual, [np.median(xx)+side*height, 2*y+height, height], loss='soft_l1')
        if not result.success or not height*.7 < result.x[2] < height*1.5:
            raise ValueError('Unconstrained arc fit')
        return (*result.x, np.median(np.abs(result.fun)))

    pair = fit(left, -1), fit(right, 1)
    return pair if before else pair[::-1]


def main():
    import rawpy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--before', nargs='+', type=Path, required=True)
    parser.add_argument('--after', nargs='+', type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for before, paths in [(True, args.before), (False, args.after)]:
        for path in paths:
            stamp = path.stem.split('_')[1]
            seconds = int(stamp[:2])*3600+int(stamp[2:4])*60+int(stamp[4:6])
            with path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            with rawpy.imread(str(path)) as raw:
                a = raw.raw_image_visible
                if (a.shape != (3728, 5600) or raw.sizes.flip or
                        not np.array_equal(raw.raw_pattern, [[0, 1], [3, 2]]) or raw.color_desc != b'RGBG'):
                    raise ValueError('Expected native Nikon RGGB orientation')
                g1 = a[::2, 1::2].astype(float)-raw.black_level_per_channel[1]
                g2 = a[1::2, ::2].astype(float)-raw.black_level_per_channel[3]
            green = (g1+g2)/2
            for fraction in (.3, .5, .7):
                sun, moon = arcs(green, before, fraction)
                rows.append(dict(seconds=seconds, sha256=digest, level=fraction,
                                 dx=sun[0]-moon[0], dy=sun[1]-moon[1], radius=sun[2],
                                 moon_radius=moon[2], solar_mad=sun[3], lunar_mad=moon[3]))
    with args.csv.open('x', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
