//! Starts the Python engine and relays requests to it.

use std::env::consts::EXE_EXTENSION;
use std::io::{self, BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Mutex, PoisonError};
use std::thread;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use serde_json::Value;
use ureq::http::Response;
use ureq::{Agent, Body};

const STOP_LIMIT: Duration = Duration::from_secs(5);

/// What the window may ask for. The shell adds the identity of the sender.
#[derive(Deserialize, Serialize)]
#[serde(rename_all(deserialize = "camelCase"), deny_unknown_fields)]
pub struct Call {
    operation_id: String,
    parameters: Value,
    dataset_id: Option<String>,
    input_version: Option<u64>,
    #[serde(default = "execute")]
    execution_mode: String,
    preview_id: Option<String>,
}

#[derive(Serialize)]
struct Envelope<'a> {
    request_id: String,
    source: &'static str,
    workspace_id: &'a str,
    #[serde(flatten)]
    call: Call,
}

#[derive(Deserialize)]
struct Health {
    workspace_id: String,
}

/// A running engine process and the only copy of its access token.
pub struct Engine {
    process: Mutex<Child>,
    connection: Connection,
    workspace_id: String,
}

struct Connection {
    agent: Agent,
    address: String,
    authorization: String,
}

fn execute() -> String {
    "execute".to_owned()
}

fn random_hex() -> io::Result<String> {
    let mut bytes = [0_u8; 32];
    getrandom::fill(&mut bytes).map_err(io::Error::other)?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}

fn unreachable(error: ureq::Error) -> String {
    format!("The engine did not answer: {error}.")
}

fn read_body(mut response: Response<Body>) -> Result<String, String> {
    let status = response.status();
    if !status.is_success() {
        return Err(format!("The engine refused the request ({status})."));
    }
    let reader = response.body_mut().with_config().limit(u64::MAX);
    reader.read_to_string().map_err(unreachable)
}

/// Returns a command that runs the engine from this source tree.
pub fn project_engine() -> Command {
    let root = PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/.."));
    let mut python = root.join(".venv/bin/python");
    if cfg!(windows) {
        python = root.join(".venv/Scripts/python.exe");
    }
    let mut command = Command::new(python);
    command.current_dir(root).args(["-m", "dataworkbench"]);
    command
}

/// Returns a command that runs the engine installed with the app.
pub fn packaged_engine(folder: &Path) -> Command {
    let program = folder.join("engine").with_extension(EXE_EXTENSION);
    let mut command = Command::new(program);
    hide_console(&mut command);
    command
}

#[cfg(windows)]
fn hide_console(command: &mut Command) {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    command.creation_flags(CREATE_NO_WINDOW);
}

#[cfg(not(windows))]
const fn hide_console(_command: &mut Command) {}

impl Connection {
    fn new(port: u16, token: &str) -> Self {
        let config = Agent::config_builder()
            .proxy(None)
            .http_status_as_error(false)
            .build();
        Self {
            agent: config.into(),
            address: format!("http://127.0.0.1:{port}"),
            authorization: format!("Bearer {token}"),
        }
    }

    fn workspace_id(&self) -> Result<String, String> {
        let response = self
            .agent
            .get(format!("{}/health", self.address))
            .header("Authorization", &self.authorization)
            .call()
            .map_err(unreachable)?;
        let health: Health =
            serde_json::from_str(&read_body(response)?).map_err(|error| error.to_string())?;
        Ok(health.workspace_id)
    }

    fn post(&self, envelope: &Envelope<'_>) -> Result<String, String> {
        let response = self
            .agent
            .post(format!("{}/operations", self.address))
            .header("Authorization", &self.authorization)
            .send_json(envelope)
            .map_err(unreachable)?;
        read_body(response)
    }
}

impl Engine {
    /// Starts the engine and waits until it answers.
    pub fn start(mut command: Command, workspace: &Path, log: Stdio) -> Result<Self, String> {
        let failed = |error: io::Error| format!("The engine could not start: {error}.");
        let token = random_hex().map_err(failed)?;
        let mut process = command
            .args(["--managed", "--port", "0"])
            .arg("--workspace")
            .arg(workspace)
            .env("DATAWORKBENCH_TOKEN", &token)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(log)
            .spawn()
            .map_err(failed)?;
        let mut line = String::new();
        if let Some(output) = process.stdout.take() {
            BufReader::new(output)
                .read_line(&mut line)
                .map_err(failed)?;
        }
        let Ok(port) = line.trim().parse() else {
            return Err("The engine stopped while starting.".to_owned());
        };
        let connection = Connection::new(port, &token);
        let workspace_id = connection.workspace_id()?;
        Ok(Self {
            process: Mutex::new(process),
            connection,
            workspace_id,
        })
    }

    /// Runs an operation as the user and returns the engine's JSON unchanged.
    pub fn submit(&self, call: Call) -> Result<String, String> {
        self.connection.post(&Envelope {
            request_id: random_hex().map_err(|error| error.to_string())?,
            source: "gui",
            workspace_id: &self.workspace_id,
            call,
        })
    }

    /// Asks the engine to finish, and ends it if it takes too long.
    pub fn stop(&self) {
        let mut process = self.process.lock().unwrap_or_else(PoisonError::into_inner);
        drop(process.stdin.take());
        let deadline = Instant::now() + STOP_LIMIT;
        while matches!(process.try_wait(), Ok(None)) && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(20));
        }
        if matches!(process.try_wait(), Ok(None)) {
            let _ = process.kill();
            let _ = process.wait();
        }
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    fn call(value: Value) -> Call {
        serde_json::from_value(value).unwrap()
    }

    fn start_error(command: Command) -> String {
        let started = Engine::start(command, Path::new("unused"), Stdio::null());
        started.err().unwrap()
    }

    fn submit(engine: &Engine, value: Value) -> Value {
        serde_json::from_str(&engine.submit(call(value)).unwrap()).unwrap()
    }

    #[test]
    fn a_file_is_imported_read_and_kept_after_a_restart() {
        let folder = tempfile::tempdir().unwrap();
        let source = folder.path().join("a.csv");
        std::fs::write(&source, "a,b\n0.1,9007199254740993\n").unwrap();
        let workspace = folder.path().join("workspace");
        let engine = Engine::start(project_engine(), &workspace, Stdio::null()).unwrap();
        let imported = submit(
            &engine,
            json!({"operationId": "dataset.import", "parameters": {"path": source}}),
        );
        engine.stop();
        let status = engine.process.lock().unwrap().try_wait().unwrap();
        assert!(status.unwrap().success());

        let reopened = Engine::start(project_engine(), &workspace, Stdio::null()).unwrap();
        let page = submit(
            &reopened,
            json!({
                "operationId": "dataset.read_page",
                "parameters": {},
                "datasetId": imported["dataset_id"],
                "inputVersion": 1,
            }),
        );
        reopened.stop();
        assert_eq!(page["data"]["rows"], json!([[0.1, "9007199254740993"]]));
    }

    #[test]
    fn the_window_cannot_choose_who_it_is() {
        let forged = json!({"operationId": "dataset.list", "parameters": {}, "source": "ai"});
        assert!(serde_json::from_value::<Call>(forged).is_err());
    }

    #[test]
    fn a_missing_engine_is_reported() {
        let command = Command::new("no-such-python");
        let error = start_error(command);
        assert!(error.starts_with("The engine could not start"));
    }

    #[test]
    fn a_missing_packaged_engine_is_reported() {
        let folder = tempfile::tempdir().unwrap();
        let command = packaged_engine(folder.path());
        let program = PathBuf::from(command.get_program());
        assert_eq!(program.parent(), Some(folder.path()));
        assert_eq!(program.file_stem().unwrap(), "engine");
        let error = start_error(command);
        assert!(error.starts_with("The engine could not start"));
    }

    #[test]
    fn an_engine_that_exits_early_is_reported() {
        let command = Command::new(env!("CARGO"));
        let error = start_error(command);
        assert_eq!(error, "The engine stopped while starting.");
    }
}
