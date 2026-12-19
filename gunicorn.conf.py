bind = "0.0.0.0:8000"
workers = 4
loglevel = "info"
accesslog = "-"
timeout = 120


def post_fork(server, worker):
    # Only worker 1 starts the scheduler — prevents all 4 workers from running duplicate sync jobs.
    if worker.age == 1:
        from scheduler import start_scheduler
        start_scheduler()
