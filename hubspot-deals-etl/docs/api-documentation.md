# Service interface and remaining integration

Current executable interface: python run.py --tenant TENANT --scan SCAN.

The supplied generator config specifies development port 5200, stage port
5201 and production port 5202. Generate the supplied organization's Flask
service from the official generator and wire the tested HubSpot client and
page loader to its scan lifecycle. The generated template must not log tokens.

Then verify its health endpoint, scan creation, polling, result retrieval,
pause/resume and Swagger documentation (/docs/) with a test account. Do not
report a successful live extraction until the actual database confirms it.
