import numpy as np

class Track:
    '''A closed racing line, described by its points in meters.'''

    def __init__(self, x, y):
        self.x = np.asarray(x, dtype=float)
        self.y = np.asarray(y, dtype=float)
        points = np.column_stack((self.x, self.y))
        previous, following = np.roll(points, 1, axis=0), np.roll(points, -1, axis=0)

        # Distance from each point to the next one, the last point being linked to the first
        self.step = np.linalg.norm(following - points, axis=1)
        self.length = self.step.sum()
        self.distance = np.concatenate(([0], np.cumsum(self.step)[:-1]))
        self.curvature = self._curvature(previous, points, following)

    @classmethod
    def from_csv(cls, path):
        '''Loads a racing line from the TUMFTM database: one `x, y` line per point, after a header.'''
        data = np.loadtxt(path, delimiter=',', skiprows=1)
        return cls(data[:, 0], data[:, 1])

    @staticmethod
    def _curvature(a, b, c):
        '''Signed curvature (1/m) of the circle going through 3 points, positive when turning left.'''
        ab, bc, ac = b - a, c - b, c - a
        cross = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
        lengths = np.linalg.norm(ab, axis=1) * np.linalg.norm(bc, axis=1) * np.linalg.norm(ac, axis=1)
        return 2 * cross / lengths
