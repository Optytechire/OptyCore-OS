# OptyCore OS Server

OptyCore OS 0.0.8 Server provides a Debian 13 amd64 console, the OptyCore CLI and a systemd-managed local inference service. The included Qwen2.5 0.5B Q4_K_M model runs offline. The inference service listens on 127.0.0.1:8080. It can select an available accelerator and falls back to CPU when appropriate.

After installation, sign in at the console. Check the inference service with:

    systemctl status optycore-inference
    optycore inference-serve --plan

Submit a local task and process it with the same unprivileged user account:

    optycore task-submit "Draft a brief project update" \
      --provider llama_cpp --endpoint http://127.0.0.1:8080 --model opty-core-default \
      --idempotency-key status-update-001
    optycore task-worker

Use optycore tasks to inspect the queue. Tasks retain their human approval step. From a separate console, use optycore task-show and optycore task-approve with the task identifier.

## Native updates

    optycore update status
    sudo optycore update check
    sudo optycore update apply

APT authenticates Debian base-system updates and the signed OptyCore package. After updating OptyCore, restart its inference service with sudo systemctl restart optycore-inference. Restart foreground workers to pick up the new package. [Update workflow](UPDATES.md)

The Server image starts at a text login and omits the Desktop browser, display manager, desktop shell, and bundled speech assets. Remote administration can be configured at the operator's discretion. The supplied inference service accepts local connections.

## Building the Server image

Use a verified 0.0.8 Desktop base in a disposable Linux build environment. Verify the base ISO and its live-filesystem digest, unpack the SquashFS to a clean staging root, then run sh image/server/stage.sh with that root. Recreate the SquashFS, filesystem size, package manifest, ISO checksums and hybrid image using the recorded installer boot recipe. Keep the Desktop base and boot payload immutable during staging. Verify the resulting Server ISO and test an offline installation and disk boot before publication.
