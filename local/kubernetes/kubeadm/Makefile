PYTHON ?= python3
VENV ?= .venv
ANSIBLE_PLAYBOOK := $(VENV)/bin/ansible-playbook
ANSIBLE_INVENTORY := $(VENV)/bin/ansible-inventory
ANSIBLE_ARGS ?=
NODE ?=

.PHONY: setup inventory syntax prepare join check-labels check-label-one labels label-one node-bootstrap bootstrap

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/python -m pip install --upgrade pip
	$(VENV)/bin/python -m pip install -r requirements.txt

inventory:
	$(ANSIBLE_INVENTORY) --graph

syntax:
	$(ANSIBLE_PLAYBOOK) --syntax-check playbooks/site.yml
	$(ANSIBLE_PLAYBOOK) --syntax-check playbooks/check-labels.yml

prepare:
	$(ANSIBLE_PLAYBOOK) playbooks/prepare-nodes.yml $(ANSIBLE_ARGS)

join:
	$(ANSIBLE_PLAYBOOK) playbooks/join-workers.yml $(ANSIBLE_ARGS)

check-labels:
	$(ANSIBLE_PLAYBOOK) playbooks/check-labels.yml $(ANSIBLE_ARGS)

check-label-one:
	@test -n "$(NODE)" || (echo "NODE is required" >&2; exit 2)
	$(ANSIBLE_PLAYBOOK) playbooks/check-labels.yml \
		-e '{"labbit_label_target_nodes":["$(NODE)"]}' $(ANSIBLE_ARGS)

labels:
	$(ANSIBLE_PLAYBOOK) playbooks/reconcile-labels.yml $(ANSIBLE_ARGS)

label-one:
	@test -n "$(NODE)" || (echo "NODE is required" >&2; exit 2)
	$(ANSIBLE_PLAYBOOK) playbooks/reconcile-labels.yml \
		-e '{"labbit_label_target_nodes":["$(NODE)"]}' $(ANSIBLE_ARGS)

node-bootstrap:
	$(ANSIBLE_PLAYBOOK) playbooks/site.yml $(ANSIBLE_ARGS)

bootstrap: node-bootstrap
