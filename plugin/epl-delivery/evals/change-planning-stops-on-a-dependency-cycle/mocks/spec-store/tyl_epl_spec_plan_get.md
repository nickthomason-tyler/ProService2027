{
  "steps": [],
  "skipped": [
    {
      "item_id": "wc-fence-sample-residential",
      "reason": "built with its permit type"
    }
  ],
  "problems": [
    "a dependency cycle through it-final-fence, rt-fence-plan-review: each waits for another in the list; remove one depends_on to break the cycle"
  ]
}
