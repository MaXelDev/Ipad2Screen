//! Icône et nom du programme, visibles dans l'Explorateur de Windows.
fn main() {
    println!("cargo:rerun-if-changed=../windows/icon.ico");
    #[cfg(windows)]
    winresource::WindowsResource::new().set_icon("../windows/icon.ico").set("ProductName", "Ipad2Screen Studio").set("FileDescription", "Ipad2Screen Studio").compile().expect("ressources Windows");
}
