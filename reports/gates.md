# Wrong decisions by gate

5000 simulated comparisons per row. Two runs of the same version disagree on 10% of cases. Allowed drop: 5 points.

| Real change | Cases | Fixed threshold: passed | Fixed threshold: blocked | Statistical: passed | Statistical: unclear | Statistical: blocked |
|---|---:|---:|---:|---:|---:|---:|
| none | 50 | 87.3% | 12.7% | 24.9% | 70.4% | 4.7% |
| none | 100 | 96.4% | 3.6% | 44.3% | 51.1% | 4.6% |
| none | 200 | 99.0% | 1.0% | 70.1% | 25.5% | 4.4% |
| none | 400 | 99.9% | 0.1% | 93.3% | 2.5% | 4.2% |
| none | 1000 | 100.0% | 0.0% | 99.9% | 0.0% | 0.1% |
| 8 points worse | 50 | 30.1% | 69.9% | 1.5% | 59.5% | 39.0% |
| 8 points worse | 100 | 26.9% | 73.1% | 0.7% | 38.5% | 60.8% |
| 8 points worse | 200 | 17.6% | 82.4% | 0.3% | 13.2% | 86.5% |
| 8 points worse | 400 | 8.0% | 92.0% | 0.1% | 1.0% | 98.9% |
| 8 points worse | 1000 | 1.1% | 98.9% | 0.0% | 0.0% | 100.0% |
