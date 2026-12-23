# SPDX-License-Identifier: MIT
"""EKOS additions to Superset: text-to-SQL and text-to-dashboard.

The model only proposes structured terms (a SQL SELECT, or a chart spec). Deterministic code in
``guard`` and ``planner`` decides whether a proposal is accepted, and Superset's own commands
build the datasets, charts and dashboard. Row values are never sent to the model.

Installed into an unmodified Superset image and registered from ``superset_config.py`` (EKOS
RFC 0319, no fork)::

    from ekos_superset.register import register as FLASK_APP_MUTATOR
"""
