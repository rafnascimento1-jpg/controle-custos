#!/bin/bash
cd ~/controle-custos
source .venv/bin/activate
streamlit run app.py --server.address 0.0.0.0

