#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

//! The desktop window and the engine process behind it.

mod engine;

use std::error::Error;
use std::fs::{File, create_dir_all};
use std::path::Path;
use std::sync::{Arc, OnceLock};
use std::thread;

use tauri::ipc::{InvokeResponseBody, Response};
use tauri::{App, AppHandle, Manager, RunEvent, State};

use engine::{Call, Engine, project_python};

type Startup = Arc<OnceLock<Result<Engine, String>>>;

fn relay(startup: &Startup, call: Call) -> Result<Response, String> {
    let engine = startup.wait().as_ref().map_err(Clone::clone)?;
    let body = engine.submit(call)?;
    Ok(Response::new(InvokeResponseBody::Json(body)))
}

#[tauri::command]
async fn submit(startup: State<'_, Startup>, call: Call) -> Result<Response, String> {
    let startup = Arc::clone(&startup);
    tauri::async_runtime::spawn_blocking(move || relay(&startup, call))
        .await
        .map_err(|error| error.to_string())?
}

fn start_engine(data: &Path) -> Result<Engine, String> {
    let describe = |error: std::io::Error| format!("Cannot use {}: {error}", data.display());
    create_dir_all(data).map_err(describe)?;
    let log = data.join("engine.log");
    let output = File::create(&log).map_err(describe)?;
    Engine::start(project_python(), &data.join("workspace"), output.into())
        .map_err(|error| format!("{error} See {}.", log.display()))
}

fn setup(app: &mut App) -> Result<(), Box<dyn Error>> {
    let data = app.path().app_data_dir()?;
    let startup = Arc::clone(&app.state::<Startup>());
    thread::spawn(move || {
        let _ = startup.set(start_engine(&data));
    });
    Ok(())
}

fn on_event(app: &AppHandle, event: RunEvent) {
    let RunEvent::Exit = event else { return };
    if let Some(Ok(engine)) = app.state::<Startup>().get() {
        engine.stop();
    }
}

fn main() -> tauri::Result<()> {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(Startup::default())
        .invoke_handler(tauri::generate_handler![submit])
        .setup(setup)
        .build(tauri::generate_context!())?
        .run(on_event);
    Ok(())
}
