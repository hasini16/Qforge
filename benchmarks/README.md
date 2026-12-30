# QueueForge Benchmarks

Install Locust:

```bash
pip install locust
```

Start the local stack:

```bash
docker compose up --build -d
```

Run the headless benchmark:

```bash
chmod +x benchmarks/run_benchmark.sh
./benchmarks/run_benchmark.sh
```

CSV outputs are written to `benchmarks/results/run_stats.csv` for pasting into `docs/BENCHMARKS.md`.
