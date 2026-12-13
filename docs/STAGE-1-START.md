# Start with the lowest GKI

This question gets a cited answer that is wrong, so it shows why tracing matters. Launch `python app.py`, enter **What is the lowest GKI in my fasting log, and on which fast?**, and click **Compare designs**. This makes about 5 small paid OpenAI requests.

1. What GKI does each design give? Work out the correct one from [the fasting log](../data/fasting_log.csv): glucose ÷ 18 ÷ ketones.
2. Open `retrieve-passages`. How many fasting entries did the search return? Which one is missing?
3. Open `calculate-values`. Are the calculations correct for the entries it was given?
4. Open `check-citations`. Why did the wrong answer pass?
5. Which span would a fix change?

In the saved final run, both designs answered 0.95 for 2026-04-25. The correct answer is 0.86, on 2026-07-18. Model output can vary, so your run may differ.

To see the same spans in the terminal, run `python -m arogya ask "What is the lowest GKI in my fasting log, and on which fast?"`. The [example trace](trace-record.example.json) shows a fasting question that was answered correctly.
