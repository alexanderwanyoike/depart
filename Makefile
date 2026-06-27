.PHONY: depart clean

depart: ## Package the Depart Blender addon as depart.zip
	rm -f depart.zip
	zip -r depart.zip depart/ -x 'depart/__pycache__/*' 'depart/*/__pycache__/*'
	@echo "Created depart.zip - install via Blender Preferences > Add-ons > Install"

clean: ## Remove build artifacts
	rm -f depart.zip
