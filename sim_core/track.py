import numpy as np

STEERING_DISTANCE = 20  # m, on each side of a point

def normals(points):
    '''Unit vectors to the left of a closed line.'''
    direction = np.roll(points, -1, axis=0) - np.roll(points, 1, axis=0)
    direction /= np.linalg.norm(direction, axis=1)[:, None]
    return np.column_stack((-direction[:, 1], direction[:, 0]))

class Track:
    '''A closed racing line, described by its points in meters.

    `open_zones` holds the (start, end) distances in meters where the car may open its movable wings.
    A zone can go over the start line, with an end before its start.
    '''

    def __init__(self, x, y, open_zones=()):
        self.x = np.asarray(x, dtype=float)
        self.y = np.asarray(y, dtype=float)
        points = np.column_stack((self.x, self.y))
        previous, following = np.roll(points, 1, axis=0), np.roll(points, -1, axis=0)

        # Distance from each point to the next one, the last point being linked to the first
        self.step = np.linalg.norm(following - points, axis=1)
        self.length = self.step.sum()
        self.distance = np.concatenate(([0], np.cumsum(self.step)[:-1]))
        self.curvature = self._smooth(self._curvature(previous, points, following))
        self.set_open_zones(open_zones)

    @classmethod
    def from_csv(cls, path, open_zones=()):
        '''Loads a racing line from the TUMFTM database: one `x, y` line per point, after a header.'''
        data = np.loadtxt(path, delimiter=',', skiprows=1)
        return cls(data[:, 0], data[:, 1], open_zones)

    def set_open_zones(self, open_zones):
        self.open_zones = list(open_zones)
        self.is_open = np.zeros(len(self.x), dtype=bool)
        for start, end in self.open_zones:
            after, before = self.distance >= start, self.distance <= end
            self.is_open |= (after & before) if start <= end else (after | before)

    def find_straights(self, min_length=250, min_radius=500):
        '''The (start, end) distances in meters of the parts where every turn is wider than `min_radius`.'''
        turns = np.flatnonzero(np.abs(self.curvature) > 1 / min_radius)
        straights = []
        for turn, following in zip(turns, np.roll(turns, -1)):
            start, end = self.distance[turn], self.distance[following]
            if (end - start) % self.length >= min_length:
                straights.append((float(start), float(end)))
        return straights

    def normals(self):
        '''Unit vectors to the left of the line, at each point.'''
        return normals(np.column_stack((self.x, self.y)))

    def _smooth(self, curvature):
        '''Mean curvature within STEERING_DISTANCE of each point: a car can't change its direction at once.
        The total angle of each corner stays the same.'''
        width = (self.step + np.roll(self.step, 1)) / 2  # length of line around each point
        edges = np.concatenate((self.distance - np.roll(self.step, 1) / 2, [self.length - self.step[-1] / 2]))
        angle = np.concatenate(([0], np.cumsum(curvature * width)))
        # One more lap on each side, so that the window can go over the start line
        edges = np.concatenate((edges[:-1] - self.length, edges[:-1], edges + self.length))
        angle = np.concatenate((angle[:-1] - angle[-1], angle[:-1], angle + angle[-1]))
        half = min(STEERING_DISTANCE, self.length / 2)
        return (np.interp(self.distance + half, edges, angle) - np.interp(self.distance - half, edges, angle)) / (2 * half)

    @staticmethod
    def _curvature(a, b, c):
        '''Signed curvature (1/m) of the circle going through 3 points, positive when turning left.'''
        ab, bc, ac = b - a, c - b, c - a
        cross = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
        lengths = np.linalg.norm(ab, axis=1) * np.linalg.norm(bc, axis=1) * np.linalg.norm(ac, axis=1)
        return 2 * cross / lengths
